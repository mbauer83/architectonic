"""The envelope every page-class response shares: `next_cursor` and `total`, beside its `items`.

A page response subclasses `PageEnvelope` and declares `items` with its own row type, so the served
document names each row type while the two paging fields mean one thing everywhere
(`src.domain.paging`, rendered by `src.application.response_shaping.page_body`).
"""

from __future__ import annotations

from src.infrastructure.rest.contracts.wire_shape import Closed


class PageEnvelope(Closed):
    """How to ask for the rest of a collection, and how large the whole of it is."""

    next_cursor: str | None
    """Null on the last page; present on every page, so a reader never asks whether it exists."""
    total: int
    """The size of the whole collection the page was cut from, not of the page."""
