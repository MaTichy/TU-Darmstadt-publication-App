from __future__ import annotations

import sqlite3
from collections import Counter
from contextlib import closing
from itertools import permutations
from unittest.mock import Mock, patch

import pandas as pd
import pytest
import requests

from pub_analyzer import catalogue as db
from pub_analyzer.core.bibtex_io import entries_to_bibtex_string, parse_entries
from pub_analyzer.core.comparison import (
    compare_publications,
    is_similar,
    reconcile,
    remove_duplicates,
)
from pub_analyzer.core.normalization import author_match, canonical_doi
from pub_analyzer.services.base import Outcome
from pub_analyzer.services.crossref import CrossrefFetcher
from pub_analyzer.services.dblp import DBLPFetcher
from pub_analyzer.services.semantic_scholar import SemanticScholarFetcher
from pub_analyzer.web import demo


@pytest.fixture
def conn(tmp_path):
    with closing(db.connect(tmp_path / "test.sqlite3")) as conn:
        yield conn


def test_idempotent_demo_and_queries(conn):
    rid = demo(conn)
    assert rid == demo(conn)
    assert len(db.snapshots(conn)) == 2
    assert len(db.papers(conn, 1)) == 8
    assert len(db.papers(conn, 1, q="voss")) == 7
    assert len(db.papers(conn, 1, q="attention", year="2021")) == 2
    assert not db.papers(conn, 1, q="'; DROP TABLE publication;--")
    assert db.contributors(conn, 1)[0]["papers"] == 7
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    assert Counter(row["outcome"] for row in db.findings(conn, rid)) == {
        "matched": 3,
        "review": 3,
        "local": 2,
        "remote": 2,
    }


def test_refuse_unrelated_database(tmp_path):
    path = tmp_path / "other.sqlite"
    with closing(sqlite3.connect(path)) as c:
        c.execute("CREATE TABLE unrelated(n)")
    with pytest.raises(ValueError):
        db.connect(path)
    with closing(sqlite3.connect(path)) as c:
        assert c.execute("SELECT name FROM sqlite_master").fetchall() == [("unrelated",)]


def test_import_rollback(conn):
    conn.execute(
        "CREATE TRIGGER interrupt_import BEFORE INSERT ON publication WHEN NEW.title='Stop' BEGIN SELECT RAISE(ABORT,'stop'); END"
    )
    rows = [{"title": "Alpha", "author": "A. Quinn"}, {"title": "Stop"}]
    with pytest.raises(sqlite3.IntegrityError):
        db.save_snapshot(conn, "batch", "file", {"BibTeX": Outcome.success(rows)})
    assert all(
        conn.execute("SELECT count(*) FROM " + t).fetchone()[0] == 0
        for t in (
            "snapshot",
            "provider",
            "author",
            "authorship",
            "publication",
            "search",
            "observation",
        )
    )


def test_distinct_observations_and_names(conn):
    row = {"title": "Data", "author": "van der Meer, Anna and Pat Doe", "ID": "alpha"}
    sid = db.save_snapshot(
        conn, "one", "online", {name: Outcome.success([row]) for name in ["a", "b"]}
    )
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 2
    assert len(db.papers(conn, sid, author="Anna van der Meer")) == 1
    assert [
        r[0]
        for r in conn.execute(
            "SELECT display_name FROM author JOIN authorship ON author_id=id ORDER BY ordinal"
        )
    ] == ["Anna van der Meer", "Pat Doe"]
    assert len(db.papers(conn, sid, author="Doe")) == 1


def test_reopen_persists(tmp_path):
    path = tmp_path / "db"
    with closing(db.connect(path)) as conn:
        rid = demo(conn)
        fid = db.findings(conn, rid)[0]["id"]
        db.decide(conn, rid, fid, "different")
    with closing(db.connect(path)) as conn:
        assert any(p["id"] == fid and p["outcome"] == "different" for p in db.findings(conn, rid))
        db.decide(conn, rid, fid, "open")
        assert db.findings(conn, rid)[0]["outcome"] == "review"
        assert conn.execute("SELECT count(*) FROM decision").fetchone()[0] == 2
        with pytest.raises(ValueError):
            db.decide(conn, rid + 1, fid, "same")


def test_source_coverage(conn):
    demo(conn)
    failed = db.save_snapshot(
        conn, "failed", "online", {"provider": Outcome("failed", [], "Timeout")}
    )
    with pytest.raises(ValueError):
        db.compare(conn, 1, failed)
    partial = db.save_snapshot(
        conn, "partial", "online", {"a": Outcome.success([]), "b": Outcome("failed", [])}
    )
    rid = db.compare(conn, 1, partial)
    assert db.comparisons(conn)[0]["provisional"]
    assert len(db.findings(conn, rid)) == 8


def test_unresolved_author_is_not_a_negative_result(conn):
    demo(conn)
    ambiguous = db.save_snapshot(
        conn, "A. Smith", "online", {"index": Outcome("partial", [], "Ambiguous author profiles")}
    )
    with pytest.raises(ValueError, match="zero records"):
        db.compare(conn, 1, ambiguous)
    assert len(db.comparisons(conn)) == 1


def test_proceedings_preserve_venue_and_authorship():
    from pub_analyzer.models import Publication

    entry = Publication.from_crossref_item(
        {
            "type": "proceedings-article",
            "container-title": ["Symposium on Collaboration"],
            "issued": {"date-parts": [[2021]]},
            "author": [{"name": "Science and Culture"}, {"family": "Patel"}],
        }
    ).to_bibtex_dict()
    assert entry["booktitle"] == "Symposium on Collaboration"
    assert entry["author"] == "{Science and Culture} and Patel"
    assert entry["year"] == "2021"


def test_doi_integrity_and_nulls():
    assert canonical_doi(" https://doi.org/10.1234/AB%2FC ") == "10.1234/ab/c"
    assert canonical_doi("doi:10.1234/Test-42") != "10.1234/test42"
    assert not is_similar({}, {})
    assert not is_similar({"doi": float("nan"), "title": "x"}, {"doi": pd.NA, "title": "z"})
    assert len(remove_duplicates([{}, {}])) == 2
    assert (
        reconcile([{"title": "same", "doi": "10.1234/a"}], [{"title": "same", "doi": "10.1234/b"}])[
            0
        ].reason
        == "Conflicting DOIs"
    )
    missing, extra = compare_publications(pd.DataFrame(), pd.DataFrame([{"title": "Title"}]))
    assert len(missing) == 1 and extra.empty and "doi" in missing


def test_one_to_one_independent_of_order():
    local = [{"title": "One", "doi": "10.1234/x"}, {"title": "Other"}]
    remote = [{"title": "Changed", "doi": "10.1234/x"}, {"title": "One", "doi": "10.1234/y"}]
    for a in permutations(local):
        for b in permutations(remote):
            items = reconcile(list(a), list(b))
            assert Counter(p.status for p in items) == {"matched": 1, "remote": 1, "local": 1}
            assert sorted(p.remote for p in items if p.remote is not None) == [0, 1]
            assert sorted(p.local for p in items if p.local is not None) == [0, 1]


def test_no_arbitrary_match():
    papers = [
        {"title": "Equal title", "doi": "10.1111/a"},
        {"title": "Equal title", "doi": "10.1111/b"},
    ]
    found = reconcile(papers, [{"title": "Equal title"}])
    assert len(found) == 3 and all(p.status == "review" for p in found)


def test_bibtex_authors_and_keys():
    for value in ["Smith, Alex and Doe, Pat", "Alex Smith and Pat Doe"]:
        records = parse_entries("@article{a,title={Title}, author={" + value + "}}")
        assert author_match("Alex Smith", records[0]["author"])
    original = [{"title": "Item", "year": "2021"}, {"title": "Item", "year": "2021"}]
    text = entries_to_bibtex_string(original)
    assert text == entries_to_bibtex_string(original)
    rows = parse_entries(text)
    assert len(rows) == len({r["ID"] for r in rows}) == 2
    with pytest.raises(ValueError):
        parse_entries("@article{ok,title={ok}}\n@article{bad,title={oops}")


def response(data):
    return Mock(**{"json.return_value": data})


def test_dblp_single_encoding():
    f = DBLPFetcher()
    with patch.object(
        f, "_make_request", return_value=response({"result": {"hits": {"hit": []}}})
    ) as get:
        assert f.search("Alex", "Smith").status == "empty"
        assert get.call_args.kwargs["params"]["q"] == "Alex Smith"


def test_scholar_pages_and_ambiguous_names():
    f = SemanticScholarFetcher()
    authors = response(
        {"data": [{"authorId": "1", "name": "Pat Reed"}, {"authorId": "2", "name": "Alex Smith"}]}
    )
    first = response({"data": [{"externalIds": {"DOI": "10.1234/y"}}], "next": 1})
    with patch.object(
        f, "_make_request", side_effect=[authors, first, response({"data": [{"title": "Next"}]})]
    ) as get:
        out = f.search("Alex", "Smith")
        assert out.status == "ok" and out.items[0]["doi"] == "10.1234/y" and len(out.items) == 2
        assert get.call_args.args[0].endswith("/2/papers")
        assert get.call_args.kwargs["params"]["offset"] == 1
    with patch.object(f, "_make_request", side_effect=[authors, first, requests.Timeout()]):
        out = f.search("Alex", "Smith")
        assert out.status == "partial" and len(out.items) == 1
    with patch.object(
        f,
        "_make_request",
        return_value=response(
            {"data": [{"authorId": str(i), "name": "Alex Smith"} for i in [1, 2]]}
        ),
    ):
        assert f.search("Alex", "Smith").status == "partial"


def test_crossref_cap_and_error():
    f = CrossrefFetcher()
    with patch.object(
        f,
        "_make_request",
        return_value=response(
            {
                "message": {
                    "total-results": 2,
                    "items": [
                        {"author": [{"given": "Alex", "family": "Smith"}], "title": ["Example"]}
                    ],
                }
            }
        ),
    ):
        result = f.search("Alex", "Smith")
        assert result.status == "partial" and result.items[0]["title"] == "Example"
    with patch.object(f, "_make_request", side_effect=requests.Timeout()):
        assert f.search("Alex", "Smith").status == "failed"


def test_google_incomplete(monkeypatch):
    import sys

    from pub_analyzer.services.google_scholar import GoogleScholarFetcher

    scholarly = Mock()
    scholarly.search_author.return_value = iter([{"name": "Alex Smith"}])
    scholarly.fill.return_value = {"publications": [{"bib": {"title": "First"}}]}
    monkeypatch.setitem(sys.modules, "scholarly", Mock(scholarly=scholarly))
    out = GoogleScholarFetcher().search("Alex", "Smith")
    assert out.status == "partial" and out.items[0]["title"] == "First"
