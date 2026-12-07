"""The two query parameters every page-class route takes, declared once.

A page is continued by `cursor` and sized by `limit` (`src.domain.paging`). Each route used to spell
both parameters, their descriptions and their bounds itself; a route that takes a page now declares
`page: PageQuery`, and the served document describes the pair the same way on every route.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated

from fastapi import Depends, Query

from src.application.artifacts.keyword_search import SEARCH_PAGE_SIZE
from src.domain.paging import PageRequest, SortKey
from src.infrastructure.rest.contracts.paging import (
    PAGE_CURSOR_DESCRIPTION,
    PAGE_LIMIT_DESCRIPTION,
    page_limit_description,
)

_Cursor = Annotated[str | None, Query(description=PAGE_CURSOR_DESCRIPTION)]


def _page_request(
    limit: Annotated[int | None, Query(
        ge=1,
        description=PAGE_LIMIT_DESCRIPTION,
    )] = None,
    cursor: _Cursor = None,
) -> PageRequest:
    return PageRequest(limit=limit, cursor=cursor)


#: A route's page arguments: `limit` and `cursor`, as one value.
PageQuery = Annotated[PageRequest, Depends(_page_request)]


def _keyword_search_page_request(
    limit: Annotated[int, Query(ge=1, description=page_limit_description(SEARCH_PAGE_SIZE))] = SEARCH_PAGE_SIZE,
    cursor: _Cursor = None,
) -> PageRequest:
    return PageRequest(limit=limit, cursor=cursor)


KeywordSearchPageQuery = Annotated[PageRequest, Depends(_keyword_search_page_request)]


def row_by_id(row: Mapping[str, object]) -> SortKey:
    """A served row's place in a collection ordered by its own `id` (an account, a token)."""
    return (str(row.get("id", "")),)

