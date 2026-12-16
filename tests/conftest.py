from __future__ import annotations

import pytest

from pub_analyzer.models import Publication


@pytest.fixture
def sample_publication() -> Publication:
    return Publication(
        title="A Survey on Deep Learning",
        authors="Max Mustermann, Jane Doe",
        year="2023",
        doi="10.1234/test.2023.001",
        entry_type="article",
        entry_id="mustermann2023survey",
        source="crossref",
    )


@pytest.fixture
def sample_bibtex_entry() -> dict[str, str]:
    return {
        "ENTRYTYPE": "article",
        "ID": "mustermann2023survey",
        "title": "A Survey on Deep Learning",
        "author": "Max Mustermann and Jane Doe",
        "year": "2023",
        "doi": "10.1234/test.2023.001",
        "journal": "Journal of AI Research",
    }


@pytest.fixture
def sample_bibtex_string() -> str:
    return """@article{mustermann2023survey,
    title = {A Survey on Deep Learning},
    author = {Max Mustermann and Jane Doe},
    year = {2023},
    doi = {10.1234/test.2023.001},
    journal = {Journal of AI Research}
}
"""


@pytest.fixture
def sample_crossref_item() -> dict:
    return {
        "DOI": "10.1234/test.2023.001",
        "title": ["A Survey on Deep Learning"],
        "author": [
            {"given": "Max", "family": "Mustermann"},
            {"given": "Jane", "family": "Doe"},
        ],
        "published-print": {"date-parts": [[2023, 6, 15]]},
        "container-title": ["Journal of AI Research"],
        "publisher": "Test Publisher",
        "type": "journal-article",
        "URL": "https://doi.org/10.1234/test.2023.001",
    }


@pytest.fixture
def mock_semantic_scholar_author_response() -> dict:
    return {
        "data": [
            {
                "authorId": "12345",
                "name": "Max Mustermann",
            }
        ]
    }


@pytest.fixture
def mock_semantic_scholar_papers_response() -> dict:
    return {
        "data": [
            {
                "paperId": "abc123",
                "title": "A Survey on Deep Learning",
                "year": 2023,
                "authors": [
                    {"name": "Max Mustermann"},
                    {"name": "Jane Doe"},
                ],
                "doi": "10.1234/test.2023.001",
            }
        ]
    }


@pytest.fixture
def mock_dblp_response() -> dict:
    return {
        "result": {
            "hits": {
                "hit": [
                    {
                        "info": {
                            "title": "A Survey on Deep Learning",
                            "year": "2023",
                            "authors": {
                                "author": [
                                    {"text": "Max Mustermann"},
                                    {"text": "Jane Doe"},
                                ]
                            },
                            "doi": "10.1234/test.2023.001",
                            "key": "journals/jair/MustermannD23",
                        }
                    }
                ]
            }
        }
    }
