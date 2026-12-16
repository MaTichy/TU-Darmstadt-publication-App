"""Conservative one-to-one linkage. Only unique identifiers can bypass review."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, cast

import pandas as pd
from rapidfuzz import fuzz, process

from pub_analyzer.config import AppConfig
from pub_analyzer.core.normalization import canonical_doi, clean, normalize_text

Record = dict[str, Any]


@dataclass(frozen=True)
class Pair:
    local: int | None
    remote: int | None
    status: str
    reason: str
    score: float | None = None


def is_similar(
    pub1: Record, pub2: Record, *, title_threshold: int = AppConfig.TITLE_SIMILARITY_THRESHOLD
) -> bool:
    """Candidate test only. A title hit still requires adjudication."""
    a, b = (canonical_doi(r.get("doi")) for r in (pub1, pub2))
    if a and b:
        return a == b
    x, y = (normalize_text(r.get("title")) for r in (pub1, pub2))
    return bool(x and y and fuzz.ratio(x, y) >= title_threshold)


def remove_duplicates(publications: list[dict[str, str]]) -> list[dict[str, str]]:
    """Only collapse records with a shared, nonempty DOI."""
    result = []
    seen = set()
    for r in publications:
        key = canonical_doi(r.get("doi"))
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        result.append(r)
    return result


def reconcile(
    local: list[Record], remote: list[Record], threshold: int = AppConfig.TITLE_SIMILARITY_THRESHOLD
) -> list[Pair]:
    """Lock unambiguous DOI pairs first, then propose reciprocal title candidates.

    Avoid arbitrary pairings in a many-to-one or one-to-many component.
    Each input row is represented exactly once, including empty records.
    """
    if not 0 < threshold <= 100:
        raise ValueError("Invalid title threshold")

    def index(rows: list[Record]) -> dict[str, list[int]]:
        keys: dict[str, list[int]] = defaultdict(list)
        for i, row in enumerate(rows):
            key = canonical_doi(row.get("doi"))
            if key:
                keys[key].append(i)
        return keys

    left, right = index(local), index(remote)
    remaining = [set(range(len(local))), set(range(len(remote)))]
    pairs = []
    for key in sorted(left.keys() & right.keys()):
        ll, rr = left[key], right[key]
        for group, ids in zip(remaining, (ll, rr), strict=True):
            group.difference_update(ids)
        if len(ll) == len(rr) == 1:
            pairs.append(Pair(ll[0], rr[0], "matched", "Same DOI"))
        else:
            pairs.extend(Pair(i, None, "review", "Repeated DOI") for i in ll)
            pairs.extend(Pair(None, j, "review", "Repeated DOI") for j in rr)
    titles = {j: normalize_text(remote[j].get("title")) for j in sorted(remaining[1])}
    titles = {j: v for j, v in titles.items() if v}

    # Two hits suffice to prove ambiguity on either side. Use both directions
    # so a third candidate can never be silently labelled absent.
    def suggestions(
        src: dict[int, str], dst: dict[int, str]
    ) -> dict[int, list[tuple[str, float, int]]]:
        return {
            i: process.extract(t, dst, scorer=fuzz.ratio, score_cutoff=threshold, limit=2)
            for i, t in src.items()
            if t
        }

    lt = {i: normalize_text(local[i].get("title")) for i in sorted(remaining[0])}
    lt = {i: v for i, v in lt.items() if v}
    forward, reverse = suggestions(lt, titles), suggestions(titles, lt)
    for i in sorted(remaining[0]):
        hits = forward.get(i, [])
        if not hits:
            pairs.append(Pair(i, None, "local", "Local only"))
            continue
        _, score, j = hits[0]
        if len(hits) != 1 or len(reverse[j]) != 1:
            pairs.append(Pair(i, None, "review", "Multiple candidates"))
            continue
        remaining[1].remove(j)
        a, b = local[i], remote[j]
        da, db = (canonical_doi(r.get("doi")) for r in (a, b))
        ya, yb = (clean(r.get("year")) for r in (a, b))
        if da and db and da != db:
            reason = "Conflicting DOIs"
        elif ya and yb and ya != yb:
            reason = "Different years"
        elif score == 100:
            reason = "Same title"
        else:
            reason = "Similar titles"
        pairs.append(Pair(i, j, "review", reason, round(score, 2)))
    for j in sorted(remaining[1]):
        if reverse.get(j):
            pairs.append(Pair(None, j, "review", "Multiple candidates"))
        else:
            pairs.append(Pair(None, j, "remote", "Source only"))
    return pairs


def compare_publications(
    local_data: pd.DataFrame, crawled_data: pd.DataFrame, config: AppConfig | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return both unmatched sets. Unreviewed suggestions stay in both."""
    a, b = (cast(list[Record], df.to_dict("records")) for df in (local_data, crawled_data))
    pairs = reconcile(a, b, (config or AppConfig()).TITLE_SIMILARITY_THRESHOLD)

    def unmatched(df: pd.DataFrame, side: str) -> pd.DataFrame:
        idx = sorted(
            i for p in pairs if p.status != "matched" and (i := getattr(p, side)) is not None
        )
        out = df.iloc[idx].copy().reset_index(drop=True)
        for field in ("title", "doi", "year", "author"):
            if field not in out:
                out[field] = ""
        return cast(pd.DataFrame, out)

    return unmatched(crawled_data, "remote"), unmatched(local_data, "local")
