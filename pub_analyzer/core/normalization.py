from __future__ import annotations

import re
import unicodedata
from typing import Any
from urllib.parse import unquote

import pandas as pd
from bibtexparser.customization import splitname

from pub_analyzer.core.bibtex_io import convert_latex_to_unicode


def clean(value: Any) -> str:
    if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
        return ""
    return str(value).strip()


def canonical_doi(value: Any) -> str:
    """Keep punctuation and suffixes significant. Decode resolver URLs once."""
    text = clean(value)
    prefix = r"^https?://(?:dx\.)?doi\.org/"
    if re.match(prefix, text, re.I):
        text = unquote(re.sub(prefix, "", text, flags=re.I))
    text = re.sub(r"^doi\s*:\s*", "", text, flags=re.I).strip().lower()
    return text if re.fullmatch(r"10\.\d+/\S+", text) else ""


def normalize_text(text: object) -> str:
    value = convert_latex_to_unicode(clean(text))
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", "", value.casefold()).split())


def names(value: Any) -> list[str]:
    """Split BibTeX authors on top-level 'and' only, keeping corporate names."""
    if isinstance(value, list):
        return [
            s
            for a in value
            if (
                s := (
                    str(a.get("name") or f"{a.get('given', '')} {a.get('family', '')}").strip()
                    if isinstance(a, dict)
                    else clean(a)
                )
            )
        ]
    text = clean(value)
    result = []
    depth = start = 0
    for m in re.finditer(r"(?<!\\)[{}]|\s+and\s+", text, re.I):
        token = m[0]
        if token == "{":
            depth += 1
        elif token == "}":
            depth = max(0, depth - 1)
        elif depth == 0:
            result.append(text[start : m.start()].strip())
            start = m.end()
    result.append(text[start:].strip())
    return [s for s in result if s]


def display_name(name: str) -> str:
    name = convert_latex_to_unicode(name)
    if name.startswith("{") and name.endswith("}"):
        return name[1:-1]
    if "," in name:
        parts = splitname(name, strict_mode=False)
        return " ".join(word for part in ("first", "von", "last", "jr") for word in parts[part])
    return name


def normalize_author(author: str | list[dict[str, str]]) -> str:
    return normalize_text(" ".join(display_name(x) for x in names(author)))


def author_match(query_author: str, pub_authors: Any) -> bool:
    """Filter candidates by surname plus optional given name. Never infer identity."""
    query = normalize_author(query_author).split()
    if not query:
        return False
    people = names(pub_authors)
    if len(people) == 1 and "," in people[0] and not people[0].startswith("{"):
        values = [p.strip() for p in people[0].split(",")]
        if all(len(x.split()) > 1 for x in values) and not any(
            x.startswith(("van ", "de ", "von ")) for x in values
        ):
            people = values
    for person in people:
        normalized = normalize_text(display_name(person))
        parts = normalized.split()
        if not parts:
            continue
        if normalized == " ".join(query):
            return True
        if len(query) == 1:
            if query[0] == parts[-1]:
                return True
            continue
        if len(parts) < 2 or parts[-len(query[1:]) :] != query[1:]:
            continue
        first, other = query[0], parts[0]
        if first == other or (min(len(first), len(other)) == 1 and first[0] == other[0]):
            return True
    return False
