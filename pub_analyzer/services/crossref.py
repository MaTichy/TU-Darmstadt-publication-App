from __future__ import annotations

from pub_analyzer.core.normalization import author_match
from pub_analyzer.models import Publication
from pub_analyzer.services.base import PublicationFetcher


class CrossrefFetcher(PublicationFetcher):
    API_URL = "https://api.crossref.org/works"

    def collect(self, query: str, items: list[dict[str, str]]) -> str:
        limit = min(self.config.CROSSREF_MAX_RESULTS, 1000)
        data = self._make_request(
            self.API_URL,
            params={
                "query.author": query,
                "filter": f"from-pub-date:{self.config.CROSSREF_FROM_DATE}",
                "rows": limit,
            },
        ).json()["message"]
        for item in data["items"]:
            if author_match(query, item.get("author", [])):
                items.append(Publication.from_crossref_item(item).to_bibtex_dict())
        if int(data.get("total-results", 0)) > len(data["items"]) or len(data["items"]) >= limit:
            return "Result limit reached"
        return ""
