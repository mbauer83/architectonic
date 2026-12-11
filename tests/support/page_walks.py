"""A paged read followed from its first page to its last.

Every read that pages answers `items`, `next_cursor` and `total` (`response_shaping.page_body`), and a
test that holds one to "nothing is lost across pages" walks it the same way whatever it reads.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def every_page(read_page: Callable[[str | None], dict[str, Any]]) -> list[dict[str, Any]]:
    """The pages `read_page` answers, asked first with no cursor and then with each page's `next_cursor`.

    A page before the last that holds no row is a walk that makes no progress, and fails here.
    """
    pages = [read_page(None)]
    while (cursor := pages[-1]["next_cursor"]) is not None:
        assert pages[-1]["items"], "a page before the last held nothing"
        pages.append(read_page(str(cursor)))
    return pages


def every_row(read_page: Callable[[str | None], dict[str, Any]]) -> list[Any]:
    """The rows of every page, in order; the pages' `total` is the number of them."""
    pages = every_page(read_page)
    rows = [row for page in pages for row in page["items"]]
    assert all(page["total"] == len(rows) for page in pages), "total is the size of the whole collection"
    return rows
