from __future__ import annotations

from pub_analyzer.core.normalization import author_match
from pub_analyzer.services.base import PublicationFetcher


class GoogleScholarFetcher(PublicationFetcher):
    def collect(self, query: str, items: list[dict[str, str]]) -> str:
        from scholarly import scholarly

        results = iter(scholarly.search_author(query))
        first = next(results, None)
        if first is None:
            return ""
        if not author_match(query, first.get("name", "")) or next(results, None) is not None:
            return "Select a more specific author name"
        author = scholarly.fill(first, sections=["publications"])
        for pub in author["publications"]:
            bib = pub.get("bib") or {}
            items.append(
                {
                    "title": bib.get("title", ""),
                    "year": str(bib.get("pub_year") or ""),
                    "author": bib.get("author") or "",
                    "doi": bib.get("doi") or "",
                    "ENTRYTYPE": "article",
                }
            )
        return "Profile listing only. Metadata may be incomplete."
