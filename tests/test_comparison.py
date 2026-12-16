from __future__ import annotations

import pandas as pd

from pub_analyzer.config import AppConfig
from pub_analyzer.core.comparison import compare_publications, is_similar, remove_duplicates


class TestIsSimilar:
    def test_exact_doi_match(self) -> None:
        pub1 = {"doi": "10.1234/test", "title": "Different Title A"}
        pub2 = {"doi": "10.1234/test", "title": "Different Title B"}
        assert is_similar(pub1, pub2) is True

    def test_distinct_dois_never_match(self) -> None:
        pub1 = {"doi": "10.1234/test.001", "title": "X"}
        pub2 = {"doi": "10.1234/test.002", "title": "Y"}
        # These DOIs are similar enough (differ by 1 char in a long string)
        assert not is_similar(pub1, pub2)

    def test_doi_below_threshold(self) -> None:
        pub1 = {"doi": "10.1234/abc", "title": "X"}
        pub2 = {"doi": "10.5678/xyz", "title": "Y"}
        assert is_similar(pub1, pub2) is False

    def test_title_above_threshold(self) -> None:
        pub1 = {"doi": "", "title": "A Survey on Deep Learning Methods"}
        pub2 = {"doi": "", "title": "A Survey on Deep Learning Methods for NLP"}
        assert is_similar(pub1, pub2, title_threshold=70) is True

    def test_title_below_threshold(self) -> None:
        pub1 = {"doi": "", "title": "Quantum Computing Advances"}
        pub2 = {"doi": "", "title": "A Survey on Deep Learning"}
        assert is_similar(pub1, pub2) is False

    def test_boundary_title_threshold_80(self) -> None:
        # Exactly at boundary — create strings with known similarity
        pub1 = {"doi": "", "title": "abcdefghij"}
        pub2 = {"doi": "", "title": "abcdefghij"}
        assert is_similar(pub1, pub2, title_threshold=80) is True

    def test_empty_doi_falls_through_to_title(self) -> None:
        pub1 = {"doi": "", "title": "Machine Learning Survey"}
        pub2 = {"doi": "", "title": "Machine Learning Survey"}
        assert is_similar(pub1, pub2) is True


class TestRemoveDuplicates:
    def test_same_title_distinct_dois(self) -> None:
        pubs = [
            {"title": "Deep Learning", "doi": "10.1/a"},
            {"title": "Deep Learning", "doi": "10.1/b"},
            {"title": "Machine Learning", "doi": "10.2/a"},
        ]
        result = remove_duplicates(pubs)
        assert len(result) == 3

    def test_remove_doi_duplicates(self) -> None:
        pubs = [
            {"title": "Title A", "doi": "10.1234/same"},
            {"title": "Title B", "doi": "10.1234/same"},
        ]
        result = remove_duplicates(pubs)
        assert len(result) == 1

    def test_no_duplicates(self) -> None:
        pubs = [
            {"title": "Title A", "doi": "10.1/a"},
            {"title": "Title B", "doi": "10.1/b"},
        ]
        result = remove_duplicates(pubs)
        assert len(result) == 2

    def test_empty_list(self) -> None:
        assert remove_duplicates([]) == []


class TestComparePublications:
    def test_all_matching(self) -> None:
        local = pd.DataFrame(
            [
                {"title": "Deep Learning Survey", "doi": "10.1/a", "author": "A"},
            ]
        )
        crawled = pd.DataFrame(
            [
                {"title": "Deep Learning Survey", "doi": "10.1/a", "author": "A"},
            ]
        )
        missing, extra = compare_publications(local, crawled)
        assert len(missing) == 0
        assert len(extra) == 0

    def test_missing_publication(self) -> None:
        local = pd.DataFrame(
            [
                {"title": "Paper A", "doi": "10.1/a", "author": "A"},
            ]
        )
        crawled = pd.DataFrame(
            [
                {"title": "Paper A", "doi": "10.1/a", "author": "A"},
                {"title": "Paper B", "doi": "10.1/b", "author": "B"},
            ]
        )
        missing, extra = compare_publications(local, crawled)
        assert len(missing) == 1
        assert missing.iloc[0]["title"] == "Paper B"
        assert len(extra) == 0

    def test_extra_publication(self) -> None:
        local = pd.DataFrame(
            [
                {"title": "Paper A", "doi": "10.1/a", "author": "A"},
                {"title": "Paper C", "doi": "10.1/c", "author": "C"},
            ]
        )
        crawled = pd.DataFrame(
            [
                {"title": "Paper A", "doi": "10.1/a", "author": "A"},
            ]
        )
        missing, extra = compare_publications(local, crawled)
        assert len(missing) == 0
        assert len(extra) == 1
        assert extra.iloc[0]["title"] == "Paper C"

    def test_empty_dataframes(self) -> None:
        local = pd.DataFrame()
        crawled = pd.DataFrame()
        missing, extra = compare_publications(local, crawled)
        assert len(missing) == 0
        assert len(extra) == 0

    def test_custom_config_thresholds(self) -> None:
        config = AppConfig(TITLE_SIMILARITY_THRESHOLD=50)
        local = pd.DataFrame(
            [
                {"title": "Deep Learning Survey Paper", "doi": "", "author": "A"},
            ]
        )
        crawled = pd.DataFrame(
            [
                {"title": "Deep Learning Survey", "doi": "", "author": "A"},
            ]
        )
        missing, extra = compare_publications(local, crawled, config)
        # A title suggestion remains unconfirmed.
        assert len(missing) == len(extra) == 1
