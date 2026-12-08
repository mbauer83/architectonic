"""The envelope every page-class response shares: `next_cursor` and `total`, beside its `items`.

A page response subclasses `PageEnvelope` and declares `items` with its own row type, so the served
document names each row type while the two paging fields mean one thing everywhere
(`src.domain.paging`, rendered by `src.application.response_shaping.page_body`).
"""

from __future__ import annotations

from pydantic import Field

from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, PageRequest
from src.infrastructure.rest.contracts.wire_nulls import NullsStated
from src.infrastructure.rest.contracts.wire_shape import Stated


def page_limit_description(default: int) -> str:
    return f"Items per page; default {default}, at most {MAX_LIMIT} (a larger number is clamped)."


PAGE_LIMIT_DESCRIPTION = page_limit_description(DEFAULT_LIMIT)
PAGE_CURSOR_DESCRIPTION = "The `next_cursor` of the previous page; omitted for the first."


class PageBody(Stated):
    """Paging fields for a read whose inputs are sent in a body."""

    limit: int | None = Field(default=None, ge=1, description=PAGE_LIMIT_DESCRIPTION)
    cursor: str | None = Field(default=None, description=PAGE_CURSOR_DESCRIPTION)

    def page_request(self) -> PageRequest:
        return PageRequest(limit=self.limit, cursor=self.cursor)


class PageEnvelope(NullsStated):
    """How to ask for the rest of a collection, and how large the whole of it is.

    The same on every route: one whose rows omit their nulls (`wire_nulls`) still states
    `next_cursor: null` on its last page, because the envelope holds its own nulls.
    """

    next_cursor: str | None
    """Null on the last page; present on every page, so a reader never asks whether it exists."""
    total: int
    """The size of the whole collection the page was cut from, not of the page."""
