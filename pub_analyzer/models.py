from __future__ import annotations

from dataclasses import dataclass, field

from pub_analyzer.core.bibtex_io import stable_key


@dataclass
class Publication:
    """Represents a single academic publication."""

    title: str = ""
    authors: str = ""
    year: str = ""
    doi: str = ""
    entry_type: str = "article"
    entry_id: str = ""
    source: str = ""

    # Optional metadata
    container_title: str = ""
    publisher: str = ""
    abstract: str = ""
    issn: str = ""
    isbn: str = ""
    url: str = ""
    pub_type: str = ""
    language: str = ""
    page: str = ""
    volume: str = ""
    issue: str = ""
    published_print: str = ""
    published_online: str = ""
    reference_count: str = ""
    subject: str = ""
    extra_fields: dict[str, str] = field(default_factory=dict)

    def to_bibtex_dict(self) -> dict[str, str]:
        """Convert to a dict suitable for bibtexparser's BibDatabase."""
        entry: dict[str, str] = {
            "ENTRYTYPE": self.entry_type,
            "ID": self.entry_id or self._generate_id(),
            "title": self.title,
            "author": self.authors,
            "year": self.year,
        }
        if self.doi:
            entry["doi"] = self.doi
        if self.container_title:
            entry[
                "booktitle" if self.entry_type in {"inproceedings", "incollection"} else "journal"
            ] = self.container_title
        if self.publisher:
            entry["publisher"] = self.publisher
        if self.url:
            entry["url"] = self.url
        if self.page:
            entry["pages"] = self.page
        if self.volume:
            entry["volume"] = self.volume
        if self.issue:
            entry["number"] = self.issue
        if self.isbn:
            entry["isbn"] = self.isbn
        if self.issn:
            entry["issn"] = self.issn
        if self.abstract:
            entry["abstract"] = self.abstract
        # Remove empty values
        return {k: v for k, v in entry.items() if v}

    def _generate_id(self) -> str:
        if self.doi:
            return self.doi
        return stable_key({"title": self.title, "author": self.authors, "year": self.year})

    @classmethod
    def from_bibtex_entry(cls, entry: dict[str, str]) -> Publication:
        """Create a Publication from a bibtexparser entry dict."""
        return cls(
            title=entry.get("title", ""),
            authors=entry.get("author", ""),
            year=entry.get("year", ""),
            doi=entry.get("doi", ""),
            entry_type=entry.get("ENTRYTYPE", "article"),
            entry_id=entry.get("ID", ""),
            source="bibtex",
            container_title=entry.get("journal", entry.get("booktitle", "")),
            publisher=entry.get("publisher", ""),
            abstract=entry.get("abstract", ""),
            url=entry.get("url", ""),
            page=entry.get("pages", ""),
            volume=entry.get("volume", ""),
            issue=entry.get("number", ""),
            isbn=entry.get("isbn", ""),
            issn=entry.get("issn", ""),
        )

    @classmethod
    def from_crossref_item(cls, item: dict) -> Publication:
        """Create a Publication from a Crossref API response item."""
        # Parse authors
        authors_list = []
        for a in item.get("author", []):
            if a.get("name"):
                authors_list.append("{" + a["name"] + "}")
            else:
                name = " ".join(s for s in (a.get("given"), a.get("family")) if s)
                if name:
                    authors_list.append(name)
        authors = " and ".join(authors_list)

        # Extract year
        year = ""
        for date_field in ("published-print", "published-online", "published", "issued"):
            date_info = item.get(date_field, {})
            parts = date_info.get("date-parts", [[None]])
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break

        # Extract dates
        def format_date(date_info: dict) -> str:
            parts = date_info.get("date-parts", [[]])
            if parts and parts[0]:
                return "-".join(str(p) for p in parts[0])
            return ""

        title_list = item.get("title", [""])
        title = title_list[0] if isinstance(title_list, list) and title_list else ""
        doi = item.get("DOI", "")
        entry_id = doi or stable_key({"title": title, "author": authors, "year": year})

        return cls(
            title=title,
            authors=authors,
            year=year,
            doi=doi,
            entry_type={
                "proceedings-article": "inproceedings",
                "book": "book",
                "book-chapter": "incollection",
            }.get(item.get("type", ""), "article"),
            entry_id=entry_id,
            source="crossref",
            container_title=(
                item.get("container-title", [""])[0]
                if isinstance(item.get("container-title"), list) and item.get("container-title")
                else item.get("container-title") or ""
            ),
            publisher=item.get("publisher", ""),
            abstract=item.get("abstract", ""),
            issn=", ".join(item.get("ISSN", [])),
            isbn=", ".join(item.get("ISBN", [])),
            url=item.get("URL", ""),
            pub_type=item.get("type", ""),
            language=item.get("language", ""),
            page=item.get("page", ""),
            volume=item.get("volume", ""),
            issue=item.get("issue", ""),
            published_print=format_date(item.get("published-print", {})),
            published_online=format_date(item.get("published-online", {})),
            reference_count=str(item.get("reference-count", "")),
            subject=", ".join(item.get("subject", [])),
        )
