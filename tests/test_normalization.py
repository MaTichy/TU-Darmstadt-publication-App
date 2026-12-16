from __future__ import annotations

from pub_analyzer.core.normalization import author_match, normalize_text


class TestNormalizeText:
    def test_basic_lowercase(self) -> None:
        assert normalize_text("Hello World") == "hello world"

    def test_unicode_normalization(self) -> None:
        # Accented characters should be stripped
        assert normalize_text("café") == "cafe"
        assert normalize_text("über") == "uber"
        assert normalize_text("naïve") == "naive"

    def test_latex_stripping(self) -> None:
        assert normalize_text(r"M{\"{u}}ller") == "muller"
        assert normalize_text(r"{\ss}") == "ss"

    def test_non_alphanumeric_removal(self) -> None:
        assert normalize_text("hello-world!") == "helloworld"
        assert normalize_text("DOI: 10.1234/test") == "doi 101234test"

    def test_empty_string(self) -> None:
        assert normalize_text("") == ""

    def test_non_string_input(self) -> None:
        assert normalize_text(42) == "42"
        assert normalize_text(None) == ""

    def test_whitespace_stripping(self) -> None:
        assert normalize_text("  hello  ") == "hello"


class TestAuthorMatch:
    def test_exact_match(self) -> None:
        assert author_match("Max Mustermann", "Max Mustermann") is True

    def test_initial_match(self) -> None:
        assert author_match("Max Mustermann", "M. Mustermann") is True

    def test_initial_query_match(self) -> None:
        assert author_match("M. Mustermann", "Max Mustermann") is True

    def test_no_match_different_last(self) -> None:
        assert author_match("Max Mustermann", "Max Mueller") is False

    def test_no_match_different_first(self) -> None:
        assert author_match("Max Mustermann", "John Mustermann") is False

    def test_single_name_edge_case(self) -> None:
        assert author_match("Max", "Max Mustermann") is False

    def test_comma_separated_authors(self) -> None:
        assert author_match("Max Mustermann", "Jane Doe, Max Mustermann, John Smith") is True

    def test_dict_list_authors(self) -> None:
        authors = [
            {"given": "Jane", "family": "Doe"},
            {"given": "Max", "family": "Mustermann"},
        ]
        assert author_match("Max Mustermann", authors) is True

    def test_no_match_in_list(self) -> None:
        assert author_match("Max Mustermann", "Jane Doe, John Smith") is False

    def test_case_insensitive(self) -> None:
        assert author_match("max mustermann", "Max Mustermann") is True
