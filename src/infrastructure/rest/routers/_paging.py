"""The two query parameters every page-class route takes, declared once.

A page is continued by `cursor` and sized by `limit` (`src.domain.paging`). Each route used to spell
both parameters, their descriptions and their bounds itself; a route that takes a page now declares
`page: PageQuery`, and the served document describes the pair the same way on every route.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated

from fastapi import Depends, Query

from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, PageRequest, SortKey


def _page_request(
    limit: Annotated[int | None, Query(
        ge=1,
        description=f"Items per page; default {DEFAULT_LIMIT}, at most {MAX_LIMIT} (a larger number is clamped).",
    )] = None,
    cursor: Annotated[str | None, Query(
        description="The `next_cursor` of the previous page; omitted for the first.",
    )] = None,
) -> PageRequest:
    return PageRequest(limit=limit, cursor=cursor)


#: A route's page arguments: `limit` and `cursor`, as one value.
PageQuery = Annotated[PageRequest, Depends(_page_request)]


def row_by_id(row: Mapping[str, object]) -> SortKey:
    """A served row's place in a collection ordered by its own `id` (an account, a token)."""
    return (str(row.get("id", "")),)

