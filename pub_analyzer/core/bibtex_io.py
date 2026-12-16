from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, cast

import pandas as pd
from bibtexparser.bibdatabase import BibDatabase
from bibtexparser.bparser import BibTexParser
from bibtexparser.bwriter import BibTexWriter

logger = logging.getLogger(__name__)

# Comprehensive LaTeX-to-Unicode mapping
LATEX_TO_UNICODE: dict[str, str] = {
    r"{\"u}": "ü",
    r"{\"o}": "ö",
    r"{\"a}": "ä",
    r"{\"U}": "Ü",
    r"{\"O}": "Ö",
    r"{\"A}": "Ä",
    r"{\"e}": "ë",
    r"{\"i}": "ï",
    r"{\"y}": "ÿ",
    r"{\ss}": "ß",
    r"{\'a}": "á",
    r"{\'e}": "é",
    r"{\'i}": "í",
    r"{\'o}": "ó",
    r"{\'u}": "ú",
    r"{\'A}": "Á",
    r"{\'E}": "É",
    r"{\'I}": "Í",
    r"{\'O}": "Ó",
    r"{\'U}": "Ú",
    r"{\`a}": "à",
    r"{\`e}": "è",
    r"{\`i}": "ì",
    r"{\`o}": "ò",
    r"{\`u}": "ù",
    r"{\^a}": "â",
    r"{\^e}": "ê",
    r"{\^i}": "î",
    r"{\^o}": "ô",
    r"{\^u}": "û",
    r"{\~n}": "ñ",
    r"{\~a}": "ã",
    r"{\~o}": "õ",
    r"{\c c}": "ç",
    r"{\c C}": "Ç",
    r"{\v s}": "š",
    r"{\v z}": "ž",
    r"{\v c}": "č",
    r"{\v S}": "Š",
    r"{\v Z}": "Ž",
    r"{\v C}": "Č",
    r"{\v r}": "ř",
    r"{\v R}": "Ř",
    r"{\v n}": "ň",
    r"{\v e}": "ě",
    r"{\v d}": "ď",
    r"{\v t}": "ť",
    r"{\H o}": "ő",
    r"{\H u}": "ű",
    r"{\k a}": "ą",
    r"{\k e}": "ę",
    r"{\l}": "ł",
    r"{\L}": "Ł",
    r"{\o}": "ø",
    r"{\O}": "Ø",
    r"{\i}": "ı",
    r"{\j}": "ȷ",
    r"{\aa}": "å",
    r"{\AA}": "Å",
    r"{\ae}": "æ",
    r"{\AE}": "Æ",
    r"{\oe}": "œ",
    r"{\OE}": "Œ",
}


def convert_latex_to_unicode(text: str) -> str:
    """Replace LaTeX character encodings with their Unicode equivalents."""
    for latex, unicode_char in LATEX_TO_UNICODE.items():
        text = text.replace(latex, unicode_char)
    # Clean up remaining braces around single characters: {X} -> X
    text = re.sub(r"\{(\w)\}", r"\1", text)
    return text


def parse_entries(content: str) -> list[dict[str, str]]:
    parser = BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    database = parser.parse(content)
    if any(re.search(r"(?m)^\s*@\w+\s*[{(]", comment) for comment in database.comments):
        raise ValueError("Malformed BibTeX entry")
    return list(database.entries)


def read_bibtex(filepath: str | Path) -> pd.DataFrame:
    return cast(pd.DataFrame, pd.DataFrame(read_bibtex_entries(filepath)))


def read_bibtex_entries(filepath: str | Path) -> list[dict[str, str]]:
    return parse_entries(Path(filepath).read_text(encoding="utf-8-sig"))


def stable_key(entry: dict[str, Any]) -> str:
    fields = {k: str(v) for k, v in entry.items() if k != "ID" and v}
    payload = json.dumps(fields, sort_keys=True, ensure_ascii=False)
    return "paper_" + hashlib.sha256(payload.encode()).hexdigest()[:16]


def _make_bib_database(entries: list[dict[str, str]]) -> BibDatabase:
    """Create a BibDatabase from a list of entry dicts, ensuring string values."""
    bib_db = BibDatabase()
    cleaned = []
    used: set[str] = set()
    for entry in entries:
        clean_entry = {}
        for key, value in entry.items():
            clean_entry[key] = "" if value is None or pd.isna(value) else str(value)
        # Remove empty values (except required keys)
        clean_entry = {k: v for k, v in clean_entry.items() if v or k in ("ENTRYTYPE", "ID")}
        if "ENTRYTYPE" not in clean_entry:
            clean_entry["ENTRYTYPE"] = "article"
        key = clean_entry.get("ID") or stable_key(clean_entry)
        key = re.sub(r"[\s,{}()]+", "_", key)
        candidate = key
        counter = 1
        while candidate in used:
            counter += 1
            candidate = f"{key}_{counter}"
        clean_entry["ID"] = candidate
        used.add(candidate)
        cleaned.append(clean_entry)
    bib_db.entries = cleaned
    bib_db.comments = []
    bib_db.preambles = []
    bib_db.strings = {}
    return bib_db


def write_bibtex(entries: list[dict[str, str]], filepath: str | Path) -> None:
    """Write a list of publication dicts to a BibTeX file."""
    filepath = Path(filepath)
    # Replace NaN values if entries came from a DataFrame
    clean_entries = []
    for entry in entries:
        clean = {k: ("" if (isinstance(v, float) and pd.isna(v)) else v) for k, v in entry.items()}
        clean_entries.append(clean)

    bib_db = _make_bib_database(clean_entries)
    writer = BibTexWriter()
    writer.indent = "    "
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(writer.write(bib_db))
    logger.info("Wrote %d entries to %s", len(entries), filepath)


def entries_to_bibtex_string(entries: list[dict[str, Any]]) -> str:
    """Convert a list of publication dicts to a BibTeX-formatted string."""
    bib_db = _make_bib_database(entries)
    writer = BibTexWriter()
    writer.indent = "    "
    return str(writer.write(bib_db))
