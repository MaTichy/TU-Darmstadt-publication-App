from __future__ import annotations

from pub_analyzer.core.normalization import author_match, names
from pub_analyzer.services.base import PublicationFetcher


class SemanticScholarFetcher(PublicationFetcher):
    API_URL = "https://api.semanticscholar.org/graph/v1"

    def collect(self, query: str, items: list[dict[str, str]]) -> str:
        candidates = self._make_request(
            self.API_URL + "/author/search", params={"query": query, "fields": "name", "limit": 50}
        ).json()
        people = [p["authorId"] for p in candidates["data"] if author_match(query, p["name"])]
        if len(people) > 1:
            return "Ambiguous author profiles"
        if not people:
            return "Author list truncated" if candidates.get("next") is not None else ""
        offset = 0
        limit = self.config.SEMANTIC_SCHOLAR_LIMIT
        while offset < limit:
            data = self._make_request(
                f"{self.API_URL}/author/{people[0]}/papers",
                params={
                    "fields": "title,year,authors,externalIds,venue",
                    "limit": min(100, limit - offset),
                    "offset": offset,
                },
            ).json()
            for row in data["data"]:
                authors = names(row.get("authors", []))
                items.append(
                    {
                        "ENTRYTYPE": "article",
                        "ID": str(row.get("paperId") or ""),
                        "author": " and ".join(authors),
                        "title": row.get("title") or "",
                        "doi": (row.get("externalIds") or {}).get("DOI") or row.get("doi") or "",
                        "journal": row.get("venue") or "",
                        "year": str(row.get("year") or ""),
                    }
                )
            if data.get("next") is None:
                return "Author list truncated" if candidates.get("next") is not None else ""
            nxt = int(data["next"])
            if nxt <= offset:
                return "Pagination stalled"
            offset = nxt
        return "Paper limit reached"
