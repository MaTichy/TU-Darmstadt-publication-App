from __future__ import annotations

import tempfile
from pathlib import Path

from pub_analyzer.core.bibtex_io import (
    convert_latex_to_unicode,
    entries_to_bibtex_string,
    read_bibtex,
    read_bibtex_entries,
    write_bibtex,
)


class TestReadBibtex:
    def test_read_valid_file(self, sample_bibtex_string: str) -> None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".bib", delete=False) as f:
            f.write(sample_bibtex_string)
            f.flush()
            df = read_bibtex(f.name)
        assert len(df) == 1
        assert df.iloc[0]["title"] == "A Survey on Deep Learning"

    def test_read_entries(self, sample_bibtex_string: str) -> None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".bib", delete=False) as f:
            f.write(sample_bibtex_string)
            f.flush()
            entries = read_bibtex_entries(f.name)
        assert len(entries) == 1
        assert entries[0]["ID"] == "mustermann2023survey"

    def test_read_empty_file(self) -> None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".bib", delete=False) as f:
            f.write("")
            f.flush()
            df = read_bibtex(f.name)
        assert len(df) == 0


class TestWriteBibtex:
    def test_write_and_read_roundtrip(self) -> None:
        entries = [
            {
                "ENTRYTYPE": "article",
                "ID": "test2023",
                "title": "Test Paper",
                "author": "John Doe",
                "year": "2023",
            }
        ]
        with tempfile.NamedTemporaryFile(suffix=".bib", delete=False) as f:
            filepath = f.name
        write_bibtex(entries, filepath)
        read_back = read_bibtex_entries(filepath)
        assert len(read_back) == 1
        assert read_back[0]["title"] == "Test Paper"
        assert read_back[0]["author"] == "John Doe"
        Path(filepath).unlink()

    def test_write_handles_nan(self) -> None:
        entries = [
            {
                "ENTRYTYPE": "article",
                "ID": "test2023",
                "title": "Test",
                "author": float("nan"),
                "year": "2023",
            }
        ]
        with tempfile.NamedTemporaryFile(suffix=".bib", delete=False) as f:
            filepath = f.name
        # Should not raise
        write_bibtex(entries, filepath)
        Path(filepath).unlink()


class TestEntriesToBibtexString:
    def test_basic_conversion(self) -> None:
        entries = [
            {
                "ENTRYTYPE": "article",
                "ID": "test2023",
                "title": "Test Paper",
                "author": "Jane Doe",
                "year": "2023",
            }
        ]
        result = entries_to_bibtex_string(entries)
        assert "@article{test2023" in result
        assert "Test Paper" in result


class TestConvertLatexToUnicode:
    def test_umlaut_conversion(self) -> None:
        assert convert_latex_to_unicode(r"M{\"u}ller") == "Müller"
        assert convert_latex_to_unicode(r"{\"o}") == "ö"

    def test_accent_conversion(self) -> None:
        assert convert_latex_to_unicode(r"{\'e}") == "é"

    def test_caron_conversion(self) -> None:
        assert convert_latex_to_unicode(r"{\v s}") == "š"

    def test_no_latex(self) -> None:
        assert convert_latex_to_unicode("plain text") == "plain text"

    def test_brace_cleanup(self) -> None:
        assert convert_latex_to_unicode("{A}dam") == "Adam"
