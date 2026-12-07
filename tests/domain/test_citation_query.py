"""The by-path read's question, asked of a source-evidence block, and the repository comparison it makes."""

from __future__ import annotations

import pytest

from src.domain.source_evidence.citation_query import (
    CitationQuery,
    UnaskableCitationQuery,
    UnreadableQueryPath,
    citation_query_asked,
)
from src.domain.source_evidence.repository_address import repository_key, same_repository

_SHOP = "https://github.com/acme/shop.git"


@pytest.mark.parametrize(
    "other",
    [
        "https://github.com/acme/shop", "https://github.com/acme/shop/", "git@github.com:acme/shop.git",
        "ssh://git@github.com/acme/shop", "https://GitHub.com/acme/shop.git", " https://github.com/acme/shop ",
    ],
)
def test_one_repository_written_many_ways_is_one(other: str) -> None:
    assert same_repository(_SHOP, other)


@pytest.mark.parametrize(
    "other",
    ["https://github.com/acme/billing", "https://gitlab.com/acme/shop", "https://github.com/Acme/Shop"],
)
def test_another_repository_is_another(other: str) -> None:
    assert not same_repository(_SHOP, other)


def test_an_address_git_reaches_without_a_credential_is_compared_too() -> None:
    assert repository_key("file:///srv/git/shop.git/") == repository_key("file:///srv/git/shop")
    assert repository_key("/srv/git/shop.git") == "srv/git/shop"


def _block(*paths: str, repository: str = _SHOP) -> dict[str, object]:
    return {"Source Repository": repository, "Source Paths": list(paths)}


class TestAFileAskedFor:
    query = CitationQuery.of("src/shop/cart.py")

    def test_a_citation_of_the_file_answers(self) -> None:
        assert self.query.matches(_block("src/shop/cart.py"))
        assert self.query.matches(_block("src/shop/cart.py#L10-L42"))

    def test_a_cited_directory_above_it_answers(self) -> None:
        assert self.query.matches(_block("src/shop/"))
        assert self.query.matches(_block("src/"))

    def test_another_file_or_a_sibling_directory_does_not(self) -> None:
        assert not self.query.matches(_block("src/shop/basket.py"))
        assert not self.query.matches(_block("src/shopping/"))

    def test_paths_without_a_repository_cite_nothing(self) -> None:
        assert not self.query.matches({"Source Paths": ["src/shop/cart.py"]})


class TestADirectoryAskedFor:
    query = CitationQuery.of("src/shop/")

    def test_what_is_cited_under_it_answers(self) -> None:
        assert self.query.matches(_block("src/shop/cart.py#L1"))
        assert self.query.matches(_block("src/shop/deep/"))

    def test_the_directory_and_what_covers_it_answer(self) -> None:
        assert self.query.matches(_block("src/shop/"))
        assert self.query.matches(_block("src/"))

    def test_a_sibling_does_not(self) -> None:
        assert not self.query.matches(_block("src/shopping/a.py"))


def test_a_named_repository_narrows_the_answer() -> None:
    query = CitationQuery.of("src/a.py", "git@github.com:acme/shop")

    assert query.matches(_block("src/a.py"))
    assert not query.matches(_block("src/a.py", repository="https://github.com/acme/billing"))


class TestAsking:
    def test_no_path_asks_nothing(self) -> None:
        assert citation_query_asked(None, None) is None
        assert citation_query_asked("", None) is None

    def test_a_repository_alone_is_refused(self) -> None:
        with pytest.raises(UnaskableCitationQuery):
            citation_query_asked(None, _SHOP)

    def test_a_path_that_is_not_a_cited_path_is_refused_with_its_reason(self) -> None:
        with pytest.raises(UnreadableQueryPath, match="glob"):
            citation_query_asked("src/*.py", None)


def test_paths_still_in_their_cell_text_are_read_by_the_codec() -> None:
    """The artifact index keeps an element's Properties as cell text; the query reads them as declared."""
    query = CitationQuery.of("src/shop/cart.py")

    assert query.matches({"Source Repository": _SHOP, "Source Paths": '["src/shop/"]'})
    assert not query.matches({"Source Repository": _SHOP, "Source Paths": "src/shop/"})
