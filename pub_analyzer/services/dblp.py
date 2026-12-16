from __future__ import annotations

import re

from pub_analyzer.core.normalization import author_match
from pub_analyzer.services.base import PublicationFetcher


class DBLPFetcher(PublicationFetcher):
    API_URL = "https://dblp.org/search/publ/api"

    def collect(self, query: str, items: list[dict[str, str]]) -> str:
        limit = min(1000, self.config.DBLP_RESULT_LIMIT)
        data = self._make_request(
            self.API_URL, params={"q": query, "format": "json", "h": limit}
        ).json()
        hits = data["result"]["hits"]
        records = hits.get("hit", [])
        for hit in records:
            info = hit["info"]
            authors = info.get("authors", {}).get("author", [])
            if isinstance(authors, (dict, str)):
                authors = [authors]
            people = [
                re.sub(r" \d{4}$", "", a if isinstance(a, str) else a["text"]) for a in authors
            ]
            if any(author_match(query, a) for a in people):
                items.append(
                    {
                        "title": info.get("title", ""),
                        "author": " and ".join(people),
                        "doi": info.get("doi") or "",
                        "year": str(info.get("year") or ""),
                        "journal": info.get("venue", ""),
                        "ENTRYTYPE": "article",
                        "ID": info.get("key", ""),
                    }
                )
        if int(hits.get("@total", 0)) > len(records) or len(records) >= limit:
            return "Result limit reached"
        return ""
