"""A cited path's reader and writer agree over everything the syntax permits.

Stated as a round trip over generated citations — files, directories, single lines and ranges, with
segments drawn from what a path may hold — not over what any writer produces today.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.domain.source_evidence.cited_path import (
    CitedPath,
    LineRange,
    UnreadableCitation,
    covers,
    read_cited_path,
    written,
)

#: A segment: anything but the separator, `#`, a glob and a backslash, and never `.` or `..`.
_SEGMENT = st.text(
    alphabet=st.characters(blacklist_characters="/#*?\\", blacklist_categories=("Cs", "Cc")),
    min_size=1, max_size=12,
).filter(lambda segment: segment not in {".", ".."})
_PATH = st.lists(_SEGMENT, min_size=1, max_size=5).map("/".join)
_LINES = st.integers(min_value=1, max_value=100_000).flatmap(
    lambda first: st.integers(min_value=first, max_value=first + 5_000).map(lambda last: LineRange(first, last))
)
_CITATION = st.one_of(
    _PATH.map(CitedPath),
    _PATH.map(lambda path: CitedPath(path, is_directory=True)),
    st.builds(lambda path, lines: CitedPath(path, lines=lines), _PATH, _LINES),
)


@given(_CITATION)
def test_what_is_written_reads_back_as_the_same_citation(cited: CitedPath) -> None:
    assert read_cited_path(written(cited)) == cited


@given(st.text(max_size=40))
def test_what_is_read_writes_back_to_text_that_reads_the_same(text: str) -> None:
    reading = read_cited_path(text)
    if isinstance(reading, CitedPath):
        assert read_cited_path(written(reading)) == reading


@pytest.mark.parametrize(
    ("text", "cited"),
    [
        ("src/shop/cart.py", CitedPath("src/shop/cart.py")),
        ("src/shop/", CitedPath("src/shop", is_directory=True)),
        ("src/shop/cart.py#L10-L42", CitedPath("src/shop/cart.py", lines=LineRange(10, 42))),
        ("src/shop/cart.py#L7", CitedPath("src/shop/cart.py", lines=LineRange(7, 7))),
        ("pages/[id].tsx", CitedPath("pages/[id].tsx")),
    ],
)
def test_each_permitted_form_reads_as_written(text: str, cited: CitedPath) -> None:
    assert read_cited_path(text) == cited
    assert written(cited) == text


def test_a_one_line_range_is_written_in_its_short_form() -> None:
    assert written(CitedPath("a.py", lines=LineRange(3, 3))) == "a.py#L3"
    assert read_cited_path("a.py#L3-L3") == read_cited_path("a.py#L3")


@pytest.mark.parametrize(
    "text",
    [
        "", "/src/a.py", "src\\a.py", "src/*.py", "src/a?.py", "src//a.py", "./src/a.py", "src/../a.py",
        "src/#L1", "src/a.py#10-42", "src/a.py#L0", "src/a.py#L42-L10", "src/a.py#Lx", "src/a.py#L1#L2",
    ],
)
def test_what_the_syntax_does_not_permit_is_refused_with_a_reason(text: str) -> None:
    reading = read_cited_path(text)

    assert isinstance(reading, UnreadableCitation)
    assert reading.text == text and reading.reason


class TestCovers:
    def test_a_directory_covers_every_file_under_it(self) -> None:
        cited = CitedPath("src/shop", is_directory=True)

        assert covers(cited, "src/shop/cart.py")
        assert covers(cited, "src/shop/deep/er.py")
        assert not covers(cited, "src/shopping/cart.py")
        assert not covers(cited, "src/shop")

    def test_a_file_covers_itself_with_or_without_a_range(self) -> None:
        assert covers(CitedPath("a.py"), "a.py")
        assert covers(CitedPath("a.py", lines=LineRange(1, 2)), "a.py")
        assert not covers(CitedPath("a.py"), "b.py")
