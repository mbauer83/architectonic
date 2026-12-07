"""The order and change window a list route takes, declared once.

Every artifact list a reader pages through takes `sort`, `order` and `updated_since`, and hands them
to `src.application.record_sorting.ordered_listing`, which the MCP list calls as well. The
parameters, their descriptions and the refusal of a window that is not a date are stated here so
that each list describes and refuses them the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Query

from src.application.record_sorting import since_stamp


@dataclass(frozen=True)
class ListingRequest:
    sort: str | None
    order: Literal["asc", "desc"]
    updated_since: str | None


def _listing_request(
    sort: Annotated[str | None, Query(
        description="The field the list is ordered by: name, type, status or last_updated (entities also "
        "domain). Unknown or absent orders by artifact id.",
    )] = None,
    order: Annotated[Literal["asc", "desc"], Query(description="The direction of `sort`.")] = "asc",
    updated_since: Annotated[str | None, Query(
        description="Only what was written at or after this moment (UTC): YYYY-MM-DD or "
        "YYYY-MM-DDTHH:MM:SSZ. An artifact with no write stamp is left out.",
    )] = None,
) -> ListingRequest:
    if updated_since:
        try:
            since_stamp(updated_since)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    return ListingRequest(sort=sort, order=order, updated_since=updated_since)


#: A list route's ordering arguments: `sort`, `order` and `updated_since`, as one value.
ListingQuery = Annotated[ListingRequest, Depends(_listing_request)]
