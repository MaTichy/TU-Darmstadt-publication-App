from __future__ import annotations

from unittest.mock import MagicMock, patch

import requests

from pub_analyzer.config import AppConfig
from pub_analyzer.services.dblp import DBLPFetcher
from pub_analyzer.services.semantic_scholar import SemanticScholarFetcher


class TestSemanticScholarFetcher:
    def setup_method(self) -> None:
        self.fetcher = SemanticScholarFetcher(AppConfig())

    @patch.object(SemanticScholarFetcher, "_make_request")
    def test_fetch_success(
        self,
        mock_request: MagicMock,
        mock_semantic_scholar_author_response: dict,
        mock_semantic_scholar_papers_response: dict,
    ) -> None:
        author_resp = MagicMock()
        author_resp.json.return_value = mock_semantic_scholar_author_response
        papers_resp = MagicMock()
        papers_resp.json.return_value = mock_semantic_scholar_papers_response

        mock_request.side_effect = [author_resp, papers_resp]

        results = self.fetcher.fetch("Max", "Mustermann")
        assert len(results) == 1
        assert results[0]["title"] == "A Survey on Deep Learning"

    @patch.object(SemanticScholarFetcher, "_make_request")
    def test_fetch_no_author_found(self, mock_request: MagicMock) -> None:
        resp = MagicMock()
        resp.json.return_value = {"data": []}
        mock_request.return_value = resp

        results = self.fetcher.fetch("Nobody", "Unknown")
        assert results == []

    @patch.object(SemanticScholarFetcher, "_make_request")
    def test_fetch_timeout(self, mock_request: MagicMock) -> None:
        mock_request.side_effect = requests.Timeout("Request timed out")
        results = self.fetcher.fetch("Max", "Mustermann")
        assert results == []

    @patch.object(SemanticScholarFetcher, "_make_request")
    def test_fetch_http_error(self, mock_request: MagicMock) -> None:
        mock_request.side_effect = requests.HTTPError("404 Not Found")
        results = self.fetcher.fetch("Max", "Mustermann")
        assert results == []


class TestDBLPFetcher:
    def setup_method(self) -> None:
        self.fetcher = DBLPFetcher(AppConfig())

    @patch.object(DBLPFetcher, "_make_request")
    def test_fetch_success(self, mock_request: MagicMock, mock_dblp_response: dict) -> None:
        resp = MagicMock()
        resp.json.return_value = mock_dblp_response
        mock_request.return_value = resp

        results = self.fetcher.fetch("Max", "Mustermann")
        assert len(results) == 1
        assert results[0]["title"] == "A Survey on Deep Learning"
        assert results[0]["doi"] == "10.1234/test.2023.001"

    @patch.object(DBLPFetcher, "_make_request")
    def test_fetch_empty_results(self, mock_request: MagicMock) -> None:
        resp = MagicMock()
        resp.json.return_value = {"result": {"hits": {"hit": []}}}
        mock_request.return_value = resp

        results = self.fetcher.fetch("Nobody", "Unknown")
        assert results == []

    @patch.object(DBLPFetcher, "_make_request")
    def test_fetch_malformed_json(self, mock_request: MagicMock) -> None:
        resp = MagicMock()
        resp.json.return_value = {}
        mock_request.return_value = resp

        results = self.fetcher.fetch("Max", "Mustermann")
        assert results == []

    @patch.object(DBLPFetcher, "_make_request")
    def test_fetch_network_error(self, mock_request: MagicMock) -> None:
        mock_request.side_effect = requests.ConnectionError("Network error")
        results = self.fetcher.fetch("Max", "Mustermann")
        assert results == []

    @patch.object(DBLPFetcher, "_make_request")
    def test_single_author_dict(self, mock_request: MagicMock) -> None:
        """DBLP returns a dict instead of list when there's only one author."""
        resp = MagicMock()
        resp.json.return_value = {
            "result": {
                "hits": {
                    "hit": [
                        {
                            "info": {
                                "title": "Solo Paper",
                                "year": "2023",
                                "authors": {"author": {"text": "Max Mustermann"}},
                                "doi": "10.1/solo",
                            }
                        }
                    ]
                }
            }
        }
        mock_request.return_value = resp

        results = self.fetcher.fetch("Max", "Mustermann")
        assert len(results) == 1
