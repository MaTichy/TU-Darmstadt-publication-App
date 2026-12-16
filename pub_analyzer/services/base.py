from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from pub_analyzer.config import AppConfig


@dataclass(frozen=True)
class Outcome:
    status: Literal["ok", "empty", "partial", "failed"]
    items: list[dict[str, str]]
    note: str = ""

    @classmethod
    def success(cls, records: list[dict[str, str]]) -> Outcome:
        return cls("ok" if records else "empty", records)


class PublicationFetcher(ABC):
    """A source result includes completeness even when a later page fails."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or AppConfig()
        self._session: requests.Session | None = None

    def _make_request(
        self, url: str, params: dict | None = None, timeout: int | None = None
    ) -> requests.Response:
        if self._session is None:
            self._session = requests.Session()
            retry = Retry(
                total=2,
                backoff_factor=0.5,
                status_forcelist=[500, 502, 503, 504],
                respect_retry_after_header=False,
            )
            self._session.mount("https://", HTTPAdapter(max_retries=retry))
        response = self._session.get(
            url, params=params, timeout=timeout or self.config.REQUEST_TIMEOUT
        )
        response.raise_for_status()
        return response

    def search(self, first_name: str, last_name: str) -> Outcome:
        items: list[dict[str, str]] = []
        query = f"{first_name} {last_name}".strip()
        if not query:
            raise ValueError("An author is required")
        try:
            note = self.collect(query, items)
            if note:
                return Outcome("partial", items, note)
            return Outcome.success(items)
        except Exception as exc:
            # One provider should never erase results from another. Avoid logging
            # queries, request URLs and response data in persisted diagnostics.
            message = type(exc).__name__
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                message = f"HTTP {exc.response.status_code}"
            return Outcome("partial" if items else "failed", items, message)
        finally:
            if self._session is not None:
                self._session.close()
                self._session = None

    def fetch(self, first_name: str, last_name: str) -> list[dict[str, str]]:
        """Compatibility API. Use search() for source status."""
        return self.search(first_name, last_name).items

    @abstractmethod
    def collect(self, query: str, items: list[dict[str, str]]) -> str:
        """Append results and return a limitation message, if applicable."""
