"""Local-only HTTP interface to the publication catalogue."""

from __future__ import annotations

import csv
import io
import secrets
import sqlite3
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.wrappers import Response

from pub_analyzer import catalogue as db
from pub_analyzer.core.bibtex_io import (
    entries_to_bibtex_string,
    parse_entries,
    read_bibtex_entries,
    write_bibtex,
)
from pub_analyzer.core.normalization import canonical_doi
from pub_analyzer.services.base import Outcome, PublicationFetcher
from pub_analyzer.services.crossref import CrossrefFetcher
from pub_analyzer.services.dblp import DBLPFetcher
from pub_analyzer.services.google_scholar import GoogleScholarFetcher
from pub_analyzer.services.semantic_scholar import SemanticScholarFetcher

SOURCES: dict[str, type[PublicationFetcher]] = {
    "Crossref": CrossrefFetcher,
    "DBLP": DBLPFetcher,
    "Semantic Scholar": SemanticScholarFetcher,
    "Google Scholar": GoogleScholarFetcher,
}


def connection() -> sqlite3.Connection:
    conn: sqlite3.Connection = g.db
    return conn


def download(records: list[db.Record], kind: str) -> Response:
    if kind == "bib":
        text = entries_to_bibtex_string(records)
        mime = "application/x-bibtex"
    elif kind == "csv":
        fields = sorted({key for row in records for key in row}) or [
            "title",
            "author",
            "year",
            "doi",
        ]
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        for row in records:
            writer.writerow(
                {
                    k: ("'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v)
                    for k, v in row.items()
                }
            )
        text = out.getvalue()
        mime = "text/csv"
    else:
        abort(404)
    return Response(
        text,
        mimetype=mime,
        headers={"Content-Disposition": f'attachment; filename="publications.{kind}"'},
    )


def demo(conn: sqlite3.Connection) -> int:
    root = Path(__file__).parent / "examples"
    ids = []
    for name in ["Lab bibliography", "Index snapshot"]:
        ids.append(
            db.save_snapshot(
                conn,
                name,
                "demo",
                {"Example": Outcome.success(read_bibtex_entries(root / (name + ".bib")))},
            )
        )
    existing = conn.execute(
        "SELECT id FROM comparison WHERE local_id=? AND remote_id=? AND author='' AND year='' ORDER BY id LIMIT 1",
        ids,
    ).fetchone()
    return int(existing[0]) if existing else db.compare(conn, ids[0], ids[1])


def create_app(database: Path) -> Flask:
    app = Flask(__name__, template_folder="ui/templates", static_folder="ui/static")
    app.config.update(
        SECRET_KEY=secrets.token_bytes(32),
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
        SESSION_COOKIE_SAMESITE="Strict",
    )
    with closing(db.connect(database)):
        pass

    @app.before_request
    def guard() -> None:
        if request.endpoint == "static":
            return
        if request.method == "POST":
            if not session.get("csrf") or not secrets.compare_digest(
                session["csrf"].encode(), request.form.get("csrf", "").encode()
            ):
                abort(403)
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        g.db = db.connect(database)

    @app.teardown_request
    def close(error: BaseException | None) -> None:
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.after_request
    def headers(res: Any) -> Any:
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                "Referrer-Policy": "no-referrer",
            }
        )
        return res

    @app.context_processor
    def menu() -> dict[str, Any]:
        return {
            "sources": SOURCES,
            "snapshots": db.snapshots(connection()),
            "runs": db.comparisons(connection()),
        }

    @app.errorhandler(ValueError)
    def invalid(e: ValueError) -> Response:
        flash(str(e))
        return redirect(url_for("home"))

    @app.get("/")
    @app.get("/collection/<int:sid>")
    def home(sid: int | None = None) -> str | Response:
        conn = connection()
        snaps = db.snapshots(conn)
        if not sid and snaps:
            sid = snaps[0]["id"]
        active = next((x for x in snaps if x["id"] == sid), None)
        if sid and not active:
            abort(404)
        filters = {k: request.args.get(k, "").strip() for k in ("q", "author", "year")}
        sid = sid or 0
        papers = db.papers(conn, sid, **filters)
        if fmt := request.args.get("format"):
            return download([p["fields"] for p in papers], fmt)
        years = conn.execute(
            "SELECT DISTINCT p.year FROM observation o JOIN publication p ON p.id=o.paper_id WHERE o.snapshot_id=? AND p.year IS NOT NULL ORDER BY p.year DESC",
            (sid,),
        ).fetchall()
        page = max(1, request.args.get("page", default=1, type=int))
        return render_template(
            "catalogue.html",
            active=active,
            records=papers[(page - 1) * 40 : page * 40],
            count=len(papers),
            page=page,
            filters=filters,
            years=years,
            leaders=db.contributors(conn, sid),
            coverage=conn.execute("SELECT * FROM provider WHERE snapshot_id=?", (sid,)).fetchall(),
        )

    @app.post("/demo")
    def load_demo() -> Response:
        rid = demo(connection())
        return redirect(url_for("review", cid=rid))

    @app.post("/import")
    def upload() -> Response:
        file = request.files["file"]
        name = Path(file.filename or "import.bib").name
        try:
            entries = parse_entries(file.read().decode("utf-8-sig"))
        except (ValueError, UnicodeError, KeyError) as exc:
            raise ValueError("Check the BibTeX syntax and UTF-8 encoding.") from exc
        sid = db.save_snapshot(connection(), name, "file", {"BibTeX": Outcome.success(entries)})
        return redirect(url_for("home", sid=sid))

    @app.post("/search")
    def search() -> Response:
        query = request.form["author"].strip()
        selected = [s for s in SOURCES if s in request.form.getlist("source")]
        if not selected or not query:
            raise ValueError("Enter an author and choose at least one source.")
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {s: pool.submit(SOURCES[s]().search, "", query) for s in selected}
            outcomes = {key: job.result() for key, job in jobs.items()}
        sid = db.save_snapshot(connection(), query, "online", outcomes)
        return redirect(url_for("home", sid=sid))

    @app.post("/compare")
    def compare() -> Response:
        cid = db.compare(
            connection(),
            int(request.form["local"]),
            int(request.form["remote"]),
            request.form.get("author", "").strip(),
            request.form.get("year", "").strip(),
        )
        return redirect(url_for("review", cid=cid))

    @app.get("/reviews")
    @app.get("/reviews/<int:cid>")
    def review(cid: int | None = None) -> str | Response:
        conn = connection()
        runs = db.comparisons(conn)
        if not cid and runs:
            cid = runs[0]["id"]
        current = next((r for r in runs if r["id"] == cid), None)
        if cid and not current:
            abort(404)
        items = db.findings(conn, cid or 0)
        counts = Counter(r["outcome"] for r in items)
        status = request.args.get("status", "")
        filtered = [r for r in items if not status or r["outcome"] == status]
        if fmt := request.args.get("format"):
            side = request.args.get("side", "rhs")
            if side not in ("lhs", "rhs"):
                abort(400)
            return download([r[side] for r in filtered if r[side]], fmt)
        page = max(1, request.args.get("page", default=1, type=int))
        return render_template(
            "review.html",
            active=current,
            records=filtered[(page - 1) * 40 : page * 40],
            total=len(items),
            status=status,
            counts=counts,
            page=page,
            count=len(filtered),
        )

    @app.post("/reviews/<int:cid>/<int:fid>")
    def verdict(cid: int, fid: int) -> Response:
        action = request.form["action"]
        if action not in {"same", "different", "open"}:
            abort(400)
        db.decide(connection(), cid, fid, action)
        return redirect(url_for("review", cid=cid, status=request.form.get("status", "")))

    @app.post("/complete")
    def complete() -> Response:
        value = request.form["citation"].strip()
        if not value or any(t in value for t in "{}\n\r"):
            raise ValueError("Use a plain title or DOI.")
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder) / "source.bib", Path(folder) / "result.bib"
            doi = canonical_doi(value)
            write_bibtex(
                [
                    {
                        "ID": "record",
                        "ENTRYTYPE": "article",
                        ("doi" if doi else "title"): doi or value,
                    }
                ],
                src,
            )
            try:
                subprocess.run(
                    ["btac", str(src), "-o", str(dst)], timeout=120, capture_output=True, check=True
                )
                result = read_bibtex_entries(dst)
                if not result:
                    raise ValueError("No matching publication.")
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError(
                    "Autocomplete failed. Check that the optional btac command is available."
                ) from exc
        return download(result, "bib")

    return app
