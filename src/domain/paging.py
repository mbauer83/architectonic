"""One page of a collection that grows with the model, and the cursor that continues it.

**A page is cut after a key, not at an offset.** The cursor names the sort key of the last item a
caller has seen, and the next page starts after it. An offset cursor skips an item when one before
it is deleted between two requests, and repeats one when an item is inserted; a key cursor does
neither for the items that did not change, because "after this key" means the same thing before and
after a write.

The token is opaque to callers. It is the key as JSON, base64url-encoded, so it travels in a query
string or a tool argument unescaped and nobody is invited to compute one. A token this module cannot
read starts from the beginning rather than failing: it is a continuation the server issued, and a
stale bookmark is not an error a reader can act on.

The caller supplies the order. Items must already be sorted by `key` in the page's `Direction`, and
`key` must be total and unique across the collection — a cursor over an order with ties silently skips
the tied rows. A descending order (most recently updated first) is the same order read backwards, so
"after the cursor" means a smaller key, not a larger one.

**A ranking has no key of its own.** A relevance-ranked search orders its hits by a score computed
for this request, so the only position a hit has is its rank. `page_of_ranking` pages such a list by
rank, through the same token, and `ranking_depth` says how many ranked hits the next page needs, so
a search asks for enough and no more. A rank is what it is: a write between two pages can move a hit
across the boundary, which is the honest limit of paging a ranking at all.

This is the one reader of a cursor. A transport passes the token through; a use case hands it here.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

#: The page size a caller gets when it asks for none.
DEFAULT_LIMIT = 50
#: The most one request may ask for, so no single answer is the whole collection.
MAX_LIMIT = 200

#: One item's position in the collection's total order, as text. Text only, so a key decoded from a
#: token compares with a key computed from an item without either side knowing the other's types; a
#: caller ordering on a number or a flag states it as text that sorts the same way.
SortKey = tuple[str, ...]
#: Which way the items run through their key order: smallest key first, or largest first.
Direction = Literal["ascending", "descending"]


@dataclass(frozen=True)
class Page[T]:
    """Some items of a collection, how to ask for the rest, and how many there are in all."""

    items: tuple[T, ...]
    next_cursor: str | None
    """Null on the last page. Present on every page, so a reader never has to ask whether it exists."""
    total: int
    """The size of the whole collection the page was cut from, not of the page."""


@dataclass(frozen=True)
class PageRequest:
    """What a caller asks of a page read: at most `limit` items, after the item `cursor` names."""

    limit: int | None = None
    cursor: str | None = None


def effective_limit(requested: int | None) -> int:
    """The page size, clamped: none asked for gets the default, and nobody gets more than the maximum."""
    if requested is None:
        return DEFAULT_LIMIT
    return max(1, min(requested, MAX_LIMIT))


def encode_cursor(key: SortKey) -> str:
    """The continuation token for the page that starts after `key`."""
    return base64.urlsafe_b64encode(json.dumps(list(key)).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> SortKey | None:
    """The key a token continues after, or None where there is no token or it cannot be read."""
    if not cursor:
        return None
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (binascii.Error, ValueError):
        return None
    if not isinstance(decoded, list) or not all(isinstance(part, str) for part in decoded):
        return None
    return tuple(decoded)


def page_in_order[T](items: Iterable[T], *, key: Callable[[T], SortKey], request: PageRequest) -> Page[T]:
    """The page `request` asks for of `items` in ascending `key` order, whatever order they came in.

    For a collection with no order of its own to keep — a set of records a reader looks up by id —
    which is most of them: the key is the order.
    """
    return page_after(sorted(items, key=key), key=key, limit=request.limit, cursor=request.cursor)


def page_after[T](
    items: Sequence[T],
    *,
    key: Callable[[T], SortKey],
    limit: int | None = None,
    cursor: str | None = None,
    direction: Direction = "ascending",
) -> Page[T]:
    """The page of `items` that follows `cursor`, at most `limit` long.

    `items` are in `key` order, running in `direction`. The comparison is on the key, so an item
    inserted before the cursor since the last page is not served on this one, and an item deleted is
    not missed.
    """
    size = effective_limit(limit)
    after = decode_cursor(cursor)
    remaining = [item for item in items if after is None or _follows(key(item), after, direction)]
    page = tuple(remaining[:size])
    more = len(remaining) > size
    return Page(
        items=page,
        next_cursor=encode_cursor(key(page[-1])) if more and page else None,
        total=len(items),
    )


def _follows(key: SortKey, cursor: SortKey, direction: Direction) -> bool:
    """Whether an item at `key` comes after the item at `cursor`, in the order the page runs."""
    match direction:
        case "ascending":
            return key > cursor
        case "descending":
            return key < cursor


def _rank_key(rank: int) -> SortKey:
    """A rank as text that sorts as the number does."""
    return (f"{rank:010d}",)


def _ranks_served(cursor: str | None) -> int:
    """How many ranked hits the pages before `cursor` served; none where the token names no rank."""
    after = decode_cursor(cursor)
    if after is None or len(after) != 1 or not after[0].isdigit():
        return 0
    return int(after[0]) + 1


def ranking_depth(limit: int | None, cursor: str | None) -> int:
    """How many leading hits of a ranking the page after `cursor` needs: those served, a page, and one
    more, which is how the page knows whether another follows it."""
    return _ranks_served(cursor) + effective_limit(limit) + 1


def page_of_ranking[T](ranked: Sequence[T], *, limit: int | None = None, cursor: str | None = None) -> Page[T]:
    """The page of a ranked list that follows `cursor`, cut by rank.

    `total` is how many hits were ranked, which for a search asked to `ranking_depth` is at least one
    more than the pages so far whenever another page exists — not the size of everything that matches.
    """
    page = page_after(list(enumerate(ranked)), key=lambda hit: _rank_key(hit[0]), limit=limit, cursor=cursor)
    return Page(items=tuple(item for _rank, item in page.items), next_cursor=page.next_cursor, total=page.total)
