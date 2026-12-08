"""The notices an engagement is shown of the rejections of its work, and dismissing one.

A rejection reaches the proposing engagement through the decision records on the enterprise remote. Each is
shown here until the engagement dismisses it or it expires (`reviews.rejection_notice_days`); the rejected
changes keep the reason in their own records either way.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.application.modeling.change_notices import notice_position, notice_row
from src.application.response_shaping import page_body
from src.domain.paging import page_after
from src.infrastructure.enterprise_review.change_notice_store import NoSuchNotice, clear_notice, shown_notices
from src.infrastructure.rest.contracts.change_notices import ChangeNoticeListResponse, ChangeNoticeResponse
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
def list_notices(page: PageQuery) -> dict[str, Any]:
    """One page of the rejections still shown: not dismissed and not expired, in the order they were decided."""
    repo = s.maybe_get_repo()
    shown = shown_notices(repo, _engagement()) if repo is not None else ()
    cut = page_after(shown, key=notice_position, limit=page.limit, cursor=page.cursor)
    return {**page_body(cut), "items": [notice_row(notice) for notice in cut.items]}


@router.delete("/api/change-notices/{notice_id}", tags=[TAG_CHANGES],
    summary="Dismiss a notice of a rejection for this engagement",
    response_model=ChangeNoticeResponse, responses=WRITE_RESPONSES, operation_id="changes_clear_notice")
def dismiss_notice(notice_id: str) -> dict[str, Any]:
    """Stop showing the notice to this engagement, answering it as it was. The rejected changes keep the reason."""
    try:
        return notice_row(s.authorized_write("changes_clear_notice", clear_notice, s.get_repo(), _engagement(),
                                             notice_id))
    except NoSuchNotice as missing:
        raise ApiError(404, "not_found", str(missing)) from missing
