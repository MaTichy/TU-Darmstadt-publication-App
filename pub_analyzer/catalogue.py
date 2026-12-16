"""SQLite catalogue. Every write API runs in one transaction on a caller-owned connection."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pub_analyzer.core.bibtex_io import convert_latex_to_unicode
from pub_analyzer.core.comparison import reconcile
from pub_analyzer.core.normalization import author_match, canonical_doi, clean, display_name, names
from pub_analyzer.services.base import Outcome

SCHEMA_VERSION = 1
APP_ID = 0x50554241
Record = dict[str, Any]


def connect(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        identifier = db.execute("PRAGMA application_id").fetchone()[0]
        if (
            not version
            and not identifier
            and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        ):
            schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
            db.executescript(
                f"BEGIN IMMEDIATE;\n{schema}\nPRAGMA application_id={APP_ID};\nPRAGMA user_version={SCHEMA_VERSION};\nCOMMIT;"
            )
        elif version != SCHEMA_VERSION or identifier != APP_ID:
            raise ValueError("Unrecognised catalogue or unsupported schema version")
    except Exception:
        db.close()
        raise
    return db


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _paper(db: sqlite3.Connection, entry: Record) -> int:
    fields = {k: clean(v) for k, v in entry.items() if clean(v)}
    raw = _json(fields)
    digest = _digest(raw)
    known = db.execute("SELECT id FROM publication WHERE digest=?", (digest,)).fetchone()
    if known:
        return int(known[0])
    year = fields.get("year", "")
    doi = canonical_doi(fields.get("doi"))
    title = convert_latex_to_unicode(fields.get("title", ""))
    venue = fields.get("journal") or fields.get("booktitle", "")
    ident = db.execute(
        "INSERT INTO publication(digest,title,doi,year,venue,fields) VALUES(?,?,?,?,?,?)",
        (
            digest,
            title,
            doi or None,
            int(year) if re.fullmatch(r"[1-9][0-9]{3}", year) else None,
            venue,
            raw,
        ),
    ).lastrowid
    assert ident is not None
    authors = [display_name(a) for a in names(fields.get("author"))]
    for i, author in enumerate(authors):
        db.execute("INSERT OR IGNORE INTO author(display_name) VALUES(?)", (author,))
        db.execute(
            "INSERT INTO authorship SELECT ?,?,id FROM author WHERE display_name=?",
            (ident, i, author),
        )
    db.execute(
        "INSERT INTO search(rowid,title,authors,doi) VALUES(?,?,?,?)",
        (ident, title, " ".join(authors), doi),
    )
    return ident


def save_snapshot(
    db: sqlite3.Connection, name: str, kind: str, providers: Mapping[str, Outcome]
) -> int:
    """Import all providers atomically, retaining repeated observations."""
    if not name.strip() or not providers:
        raise ValueError("A named source is required")
    if kind == "file" and not any(p.items for p in providers.values()):
        raise ValueError("No readable BibTeX records")
    digest = _digest(
        _json([name, kind, {s: [p.status, p.items, p.note] for s, p in providers.items()}])
    )
    with db:
        db.execute(
            "INSERT INTO snapshot(name,kind,fingerprint) VALUES(?,?,?) ON CONFLICT(fingerprint) DO NOTHING",
            (name, kind, digest),
        )
        snap = int(
            db.execute("SELECT id FROM snapshot WHERE fingerprint=?", (digest,)).fetchone()[0]
        )
        if db.execute("SELECT 1 FROM provider WHERE snapshot_id=?", (snap,)).fetchone():
            return snap
        for source, batch in providers.items():
            db.execute(
                "INSERT INTO provider VALUES(?,?,?,?,?)",
                (snap, source, batch.status, len(batch.items), batch.note),
            )
            for i, record in enumerate(batch.items):
                db.execute(
                    "INSERT INTO observation VALUES(?,?,?,?)", (snap, source, i, _paper(db, record))
                )
        return snap


def snapshots(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("""SELECT s.*,count(DISTINCT o.paper_id) AS papers,
        (SELECT count(*) FROM provider p WHERE p.snapshot_id=s.id AND status IN ('failed','partial')) AS issues
        FROM snapshot s LEFT JOIN observation o ON o.snapshot_id=s.id GROUP BY s.id ORDER BY s.id DESC""").fetchall()


def _query(q: str) -> str:
    return " AND ".join('"' + s + '"*' for s in re.findall(r"[^\W_]+", q, re.UNICODE)[:12])


def papers(
    db: sqlite3.Connection, snapshot: int, q: str = "", year: str = "", author: str = ""
) -> list[Record]:
    """Use a bound FTS query. Return each distinct record once with source names."""
    conditions = ["o.snapshot_id=?"]
    args: list[Any] = [snapshot]
    if q.strip():
        expr = _query(q)
        if not expr:
            return []
        conditions.append("p.id IN (SELECT rowid FROM search WHERE search MATCH ?)")
        args.append(expr)
    if year:
        conditions.append("p.year=?")
        args.append(year)
    sql = (
        """SELECT p.id,p.fields,p.venue,group_concat(DISTINCT o.source) AS sources
        FROM observation o JOIN publication p ON o.paper_id=p.id
        WHERE """
        + " AND ".join(conditions)
        + " GROUP BY p.id ORDER BY p.year DESC,p.title COLLATE NOCASE,p.id"
    )
    results = []
    for r in db.execute(sql, args):
        info = json.loads(r["fields"])
        if author and not author_match(author, info.get("author", "")):
            continue
        results.append(
            {"id": r["id"], "fields": info, "venue": r["venue"], "sources": r["sources"]}
        )
    return results


def contributors(db: sqlite3.Connection, snapshot: int) -> list[sqlite3.Row]:
    return db.execute(
        """SELECT a.display_name, count(DISTINCT o.paper_id) AS papers
      FROM observation o JOIN authorship j ON o.paper_id=j.paper_id JOIN author a ON j.author_id=a.id
      WHERE o.snapshot_id=? GROUP BY a.id ORDER BY papers DESC, a.display_name LIMIT 8""",
        (snapshot,),
    ).fetchall()


def compare(
    db: sqlite3.Connection, local: int, remote: int, author: str = "", year: str = ""
) -> int:
    if local == remote:
        raise ValueError("Choose two different collections")
    for ident in (local, remote):
        providers = db.execute(
            "SELECT status, row_count FROM provider WHERE snapshot_id=?", (ident,)
        ).fetchall()
        if not providers or all(r[0] == "failed" for r in providers):
            raise ValueError("No successful source for this collection")
        if all(r["status"] in {"partial", "failed"} and not r["row_count"] for r in providers):
            raise ValueError(
                "This snapshot has zero records and only partial or failed providers, so there is no trustworthy basis for comparison."
            )
    left, right = [papers(db, k, year=year, author=author) for k in (local, remote)]
    results = reconcile([x["fields"] for x in left], [x["fields"] for x in right])
    with db:
        cid = db.execute(
            "INSERT INTO comparison(local_id,remote_id,author,year) VALUES(?,?,?,?)",
            (local, remote, author, year),
        ).lastrowid
        assert cid is not None
        db.executemany(
            "INSERT INTO finding(comparison_id,local_paper,remote_paper,status,reason,score) VALUES(?,?,?,?,?,?)",
            [
                (
                    cid,
                    left[p.local]["id"] if p.local is not None else None,
                    right[p.remote]["id"] if p.remote is not None else None,
                    p.status,
                    p.reason,
                    p.score,
                )
                for p in results
            ],
        )
        return cid


def comparisons(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("""SELECT c.*,l.name AS lhs,r.name AS rhs,
      EXISTS(SELECT 1 FROM provider WHERE snapshot_id IN (l.id,r.id) AND status IN ('partial','failed')) AS provisional
      FROM comparison c JOIN snapshot l ON c.local_id=l.id JOIN snapshot r ON c.remote_id=r.id ORDER BY c.id DESC""").fetchall()


def findings(db: sqlite3.Connection, cid: int) -> list[Record]:
    rows = db.execute(
        """SELECT f.*,l.fields AS lhs,r.fields AS rhs FROM review_queue f
      LEFT JOIN publication l ON f.local_paper=l.id LEFT JOIN publication r ON f.remote_paper=r.id
      WHERE comparison_id=? ORDER BY CASE outcome WHEN 'review' THEN 0 WHEN 'remote' THEN 1 WHEN 'local' THEN 2 ELSE 3 END, f.id""",
        (cid,),
    )
    return [
        {**dict(r), "lhs": json.loads(r["lhs"] or "{}"), "rhs": json.loads(r["rhs"] or "{}")}
        for r in rows
    ]


def decide(db: sqlite3.Connection, cid: int, finding: int, verdict: str) -> None:
    with db:
        updated = db.execute(
            """INSERT INTO decision(finding_id,verdict)
          SELECT id,? FROM finding WHERE id=? AND comparison_id=? AND status='review'
          AND local_paper IS NOT NULL AND remote_paper IS NOT NULL""",
            (verdict, finding, cid),
        )
        if not updated.rowcount:
            raise ValueError("No reviewable pair at this location")
