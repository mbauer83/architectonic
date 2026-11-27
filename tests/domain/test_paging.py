"""One page of a collection, and the cursor that continues it.

The cursor is written by `encode_cursor` and read back by `page_after`, so the pair is tested as a
pair: walking the pages visits every item exactly once, including when the collection changes
between two requests — which is what an offset cursor gets wrong.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.domain.paging import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    decode_cursor,
    effective_limit,
    encode_cursor,
    page_after,
    page_of_ranking,
    ranking_depth,
)


def _key(item: str) -> tuple[str]:
    return (item,)


def _walk(items: list[str], limit: int) -> list[str]:
    seen: list[str] = []
    cursor: str | None = None
    while True:
        page = page_after(items, key=_key, limit=limit, cursor=cursor)
        seen.extend(page.items)
        cursor = page.next_cursor
        if cursor is None:
            return seen


class TestTheCursorRoundTrips:
    @pytest.mark.parametrize("key", [
        ("APP@1.a",),
        ("0", "FMD@1795797721.q23i.862e7e"),
        ("", "with spaces", "ünïcödé", "slash/and?query&chars=1"),
    ])
    def test_a_key_comes_back_as_it_went(self, key: tuple[str, ...]) -> None:
        assert decode_cursor(encode_cursor(key)) == key

    def test_the_token_needs_no_escaping_in_a_query_string(self) -> None:
        token = encode_cursor(("a b/c?d&e=f",))

        assert all(char.isalnum() or char in "-_" for char in token)

    @pytest.mark.parametrize("token", ["", None, "not base64 !!", "e30", "WzFd", "bm90IGpzb24"])
    def test_a_token_it_cannot_read_starts_from_the_beginning(self, token: str | None) -> None:
        """`e30` is `{}` and `WzFd` is `[1]`: well-formed, but not a key."""
        assert decode_cursor(token) is None
        assert page_after(["a", "b"], key=_key, limit=1, cursor=token).items == ("a",)


class TestEverythingTheCursorPermitsRoundTrips:
    """Over what a key may be — any number of parts, any text — not over the keys callers use today."""

    @given(st.tuples() | st.lists(st.text(), max_size=6).map(tuple))
    def test_any_key(self, key: tuple[str, ...]) -> None:
        assert decode_cursor(encode_cursor(key)) == key

    @given(st.lists(st.text(), unique=True, max_size=30).map(sorted), st.integers(min_value=1, max_value=12))
    def test_any_collection_walks_whole(self, items: list[str], limit: int) -> None:
        assert _walk(items, limit) == items

    @given(st.lists(st.integers(), max_size=40), st.integers(min_value=1, max_value=12))
    def test_any_ranking_walks_whole_when_each_page_asks_for_its_depth(self, ranked: list[int], limit: int) -> None:
        """A ranking may hold equal values; its pages are cut by rank, so none is lost to a tie."""
        seen: list[int] = []
        cursor: str | None = None
        while True:
            page = page_of_ranking(ranked[: ranking_depth(limit, cursor)], limit=limit, cursor=cursor)
            seen.extend(page.items)
            cursor = page.next_cursor
            if cursor is None:
                break
        assert seen == ranked


class TestARanking:
    def test_the_first_page_asks_for_one_more_than_it_serves(self) -> None:
        """The extra hit is how a page knows another follows it."""
        assert ranking_depth(5, None) == 6

    def test_a_later_page_asks_for_those_served_as_well(self) -> None:
        first = page_of_ranking(list("abcdef"), limit=2)

        assert ranking_depth(2, first.next_cursor) == 5

    def test_a_key_token_names_no_rank_and_starts_again(self) -> None:
        assert ranking_depth(2, encode_cursor(("APP@1.a",))) == 3


class TestWalkingThePages:
    @pytest.mark.parametrize("limit", [1, 2, 3, 7, 10, 11])
    def test_every_item_exactly_once(self, limit: int) -> None:
        items = [f"item-{index:02d}" for index in range(10)]

        assert _walk(items, limit) == items

    def test_the_last_page_has_no_next_cursor(self) -> None:
        page = page_after(["a", "b"], key=_key, limit=2)

        assert page.next_cursor is None
        assert page.total == 2

    def test_an_empty_collection_is_one_empty_page(self) -> None:
        page = page_after([], key=_key)

        assert page.items == ()
        assert page.next_cursor is None
        assert page.total == 0

    def test_total_counts_the_collection_not_the_page(self) -> None:
        assert page_after(list("abcdef"), key=_key, limit=2).total == 6


class TestAWriteBetweenPages:
    def test_an_item_deleted_before_the_cursor_skips_nothing(self) -> None:
        """An offset cursor would skip `d` here: the page boundary moves one to the left."""
        first = page_after(list("abcdef"), key=_key, limit=3)
        after_delete = page_after(list("bcdef"), key=_key, limit=3, cursor=first.next_cursor)

        assert first.items + after_delete.items == tuple("abcdef")

    def test_an_item_inserted_before_the_cursor_repeats_nothing(self) -> None:
        """An offset cursor would serve `c` twice here."""
        first = page_after(list("acdef"), key=_key, limit=2)
        after_insert = page_after(list("abcdef"), key=_key, limit=10, cursor=first.next_cursor)

        assert first.items == ("a", "c")
        assert after_insert.items == tuple("def")

    def test_the_item_the_cursor_names_may_itself_be_gone(self) -> None:
        first = page_after(list("abcd"), key=_key, limit=2)
        rest = page_after(["a", "c", "d"], key=_key, limit=10, cursor=first.next_cursor)

        assert rest.items == ("c", "d")


class TestThePageSize:
    def test_none_asked_for_is_the_default(self) -> None:
        assert effective_limit(None) == DEFAULT_LIMIT

    @pytest.mark.parametrize(("asked", "given"), [(0, 1), (-5, 1), (MAX_LIMIT + 1, MAX_LIMIT), (7, 7)])
    def test_it_is_clamped(self, asked: int, given: int) -> None:
        assert effective_limit(asked) == given


class TestADescendingOrder:
    """Most recent first is the key order read backwards: the cursor continues towards smaller keys."""

    def test_every_item_exactly_once(self) -> None:
        items = sorted((f"{n:03d}" for n in range(23)), reverse=True)
        seen: list[str] = []
        cursor: str | None = None
        while True:
            page = page_after(items, key=_key, limit=5, cursor=cursor, direction="descending")
            seen.extend(page.items)
            cursor = page.next_cursor
            if cursor is None:
                break

        assert seen == items

    def test_an_item_inserted_before_the_cursor_repeats_nothing(self) -> None:
        items = ["9", "7", "5", "3", "1"]
        first = page_after(items, key=_key, limit=2, direction="descending")
        grown = ["9", "8", "7", "5", "3", "1"]
        second = page_after(grown, key=_key, limit=2, cursor=first.next_cursor, direction="descending")

        assert (first.items, second.items) == (("9", "7"), ("5", "3"))
