from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AppConfig:
    """Central configuration for the Publication Analyzer."""

    TITLE_SIMILARITY_THRESHOLD: int = 80
    CROSSREF_MAX_RESULTS: int = 1000
    CROSSREF_FROM_DATE: str = "2000-01-01"
    SEMANTIC_SCHOLAR_LIMIT: int = 1000
    DBLP_RESULT_LIMIT: int = 1000
    REQUEST_TIMEOUT: int = 30
