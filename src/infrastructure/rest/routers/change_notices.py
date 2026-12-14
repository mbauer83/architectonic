"""The notices an engagement is shown of the rejections of its work, and dismissing one.

A rejection reaches the proposing engagement through the decision records on the enterprise remote. Each is
shown here until the engagement dismisses it or it expires (`reviews.rejection_notice_days`); the rejected
changes keep the reason in their own records either way, and the promotions it names can still be taken back
under its id for as long as the decision record is held.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from src.application.modeling.change_notices import notice_position
from src.application.response_shaping import page_body
from src.domain.paging import page_after
from src.infrastructure.enterprise_review.change_notice_store import (
    NoSuchNotice,
    NothingToTakeBack,
    clear_notice,
    listed_notices,
    take_back_notice,
)
from src.infrastructure.rest.contracts.change_notices import (
    ChangeNoticeListResponse,
    ChangeNoticeResponse,
    TakeBackResponse,
)
from src.infrastructure.rest.contracts.errors import ApiError
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_CHANGES, WRITE_RESPONSES
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter()


def _engagement() -> str | None:
    served = _served.current()
    return served.name if served is not None else None


@router.get("/api/change-notices", tags=[TAG_CHANGES],
    summary="List the rejections of this engagement's proposed work it is shown",
    response_model=ChangeNoticeListResponse, responses=READ_RESPONSES, operation_id="changes_list_notices")
def list_notices(
    page: PageQuery,
    with_take_back_left: Annotated[bool, Query(description=(
        "Also list the rejections whose notice was dismissed or has expired and whose promotions can still be "
        "taken back (`shown` false)."
    ))] = False,
) -> dict[str, Any]:
    """One page of the rejections still shown: not dismissed and not expired, in the order they were decided."""
    repo = s.maybe_get_repo()
    listed = listed_notices(repo, _engagement(), with_take_back_left=with_take_back_left) if repo is not None else ()
    cut = page_after(listed, key=lambda one: notice_position(one.notice), limit=page.limit, cursor=page.cursor)
    return {**page_body(cut), "items": [one.row() for one in cut.items]}


@router.delete("/api/change-notices/{notice_id}", tags=[TAG_CHANGES],
    summary="Dismiss a notice of a rejection for this engagement",
    response_model=ChangeNoticeResponse, responses=WRITE_RESPONSES, operation_id="changes_clear_notice")
def dismiss_notice(notice_id: str) -> dict[str, Any]:
    """Stop showing the notice to this engagement, answering it as it was. The rejected changes keep the reason,
    and the promotions it names can still be taken back under its id."""
    try:
        return s.authorized_write("changes_clear_notice", clear_notice, s.get_repo(), _engagement(), notice_id).row()
    except NoSuchNotice as missing:
        raise ApiError(404, "not_found", str(missing)) from missing


class TakeBackBody(BaseModel):
    dry_run: bool = Field(
        default=True,
        description="Answer what taking back would do, verified, and change nothing. False carries it out.",
    )


@router.post("/api/change-notices/{notice_id}/take-back", tags=[TAG_CHANGES],
    summary="Take the rejected promotions of a notice back into this engagement",
    response_model=TakeBackResponse, responses=WRITE_RESPONSES, operation_id="changes_take_back_promotions")
def take_back(notice_id: str, body: TakeBackBody) -> dict[str, Any]:
    """Restore every artifact the notice — shown, dismissed or expired — names as a rejected promotion to where
    it lay in the engagement, with the relations it had, name it again wherever its reference was named, and
    remove the reference. Both
    repositories are verified whole; a finding the act introduced undoes all of it. Where the act leaves
    nothing else on the notice, the notice is dismissed with it (`notice_dismissed`). Refused (409) where the
    notice names promotions and none is left to take back (`take_back_left` false)."""
    try:
        return s.authorized_write(
            "changes_take_back_promotions", take_back_notice, s.get_repo(), _engagement(), notice_id,
            dry_run=body.dry_run,
        ).row()
    except NoSuchNotice as missing:
        raise ApiError(404, "not_found", str(missing)) from missing
    except NothingToTakeBack as nothing:
        raise ApiError(409, "conflict", str(nothing)) from nothing
    except ValueError as refused:
        raise ApiError(400, "validation_error", str(refused)) from refused
