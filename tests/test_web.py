from __future__ import annotations

import io
import re
from unittest.mock import patch

import pytest

from pub_analyzer.core.bibtex_io import parse_entries
from pub_analyzer.services.base import Outcome
from pub_analyzer.web import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "app.db")
    app.testing = True
    with app.test_client() as c:
        assert c.get("/").status_code == 200
        yield c


def submit(client, path, **data):
    with client.session_transaction() as state:
        data["csrf"] = state["csrf"]
    return client.post(path, data=data, follow_redirects=True)


def test_demo_review_and_export(client):
    assert b"Conflicting DOIs" in submit(client, "/demo").data
    assert b"Keep separate" in client.get("/reviews/1?status=review").data
    result = client.get("/reviews/1?status=remote&side=rhs&format=bib")
    assert len(parse_entries(result.text)) == 2
    assert len(parse_entries(client.get("/collection/1?format=bib").text)) == 8
    assert client.get("/collection/1?format=csv&q=Mira").text.count("\n") == 8
    assert b"3 findings" in client.get("/reviews/1?status=matched").data


def test_local_posts_and_host(client):
    assert client.post("/demo").status_code == 403
    assert client.get("/", headers={"Host": "unexpected.example"}).status_code == 400
    assert client.get("/collection/42").status_code == 404


def test_compare_starts_with_two_different_collections(client):
    submit(client, "/demo")
    for path, pair in [("/", ["2", "1"]), ("/collection/1", ["1", "2"]), ("/reviews", ["1", "2"])]:
        form = client.get(path).text.split('id="compare"', 1)[1].split("</dialog>", 1)[0]
        assert re.findall(r'<option\s+value="(\d+)"\s+selected', form) == pair


def test_import_and_compare(client):
    for name in ["a.bib", "b.bib"]:
        data = b"@article{b, title={A title},year={2024},author={Smith, Alex and Doe, Pat}}"
        assert b"A title" in submit(client, "/import", file=(io.BytesIO(data), name)).data
    page = submit(client, "/compare", local="1", remote="2", author="Alex Smith", year="2024")
    assert b"Same title" in page.data
    assert b"Reopen" in submit(client, "/reviews/1/1", action="same").data
    assert b"Keep separate" in submit(client, "/reviews/1/1", action="open").data
    assert (
        b"Check the BibTeX"
        in submit(client, "/import", file=(io.BytesIO(b"\xffbad"), "bad.bib")).data
    )


def test_partial_results_never_appear_complete(client):
    submit(client, "/demo")
    with patch(
        "pub_analyzer.services.dblp.DBLPFetcher.search",
        return_value=Outcome("partial", [{"title": "A"}], "Limit"),
    ):
        assert b"Partial coverage" in submit(client, "/search", author="Alex", source="DBLP").data
    assert b"provisional" in submit(client, "/compare", local=1, remote=3).data
    with patch(
        "pub_analyzer.services.dblp.DBLPFetcher.search",
        return_value=Outcome("failed", [], "Timeout"),
    ):
        assert b"Search failed" in submit(client, "/search", author="Alex", source="DBLP").data
    assert b"No successful source" in submit(client, "/compare", local=1, remote=4).data


def test_citation_completion_uses_ephemeral_files(client):
    def generate(args, **kw):
        from pathlib import Path

        Path(args[-1]).write_text("@article{a,title={Completed}}")

    with patch("pub_analyzer.web.subprocess.run", side_effect=generate) as run:
        result = submit(client, "/complete", citation="Title")
        assert "Completed" in result.text
        from pathlib import Path

        assert not Path(run.call_args.args[0][-1]).parent.exists()


def test_csv_safety_html_escape(client):
    data = b"@article{a,title={=2+2},author={<b>Author</b>}}"
    result = submit(client, "/import", file=(io.BytesIO(data), "a.bib"))
    assert b"<b>Author</b>" not in result.data
    assert "'=2+2" in client.get("/collection/1?format=csv").text
