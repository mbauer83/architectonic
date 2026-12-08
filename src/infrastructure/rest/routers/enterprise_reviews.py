"""The open reviews of the enterprise repository, on the deployment that holds authority over it.

An enterprise maintainer reads here what engagements have proposed: each open review branch, and per
artifact what upstream says beside what the branch would make it say.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.application.modeling.enterprise_review import review_position, review_row
from src.application.response_shaping import page_body
from src.domain.paging import page_after
from src.infrastructure.enterprise_review.authority import NoEnterpriseAuthority, reviewed_repository
from src.infrastructure.enterprise_review.open_reviews import open_reviews
from src.infrastructure.rest.contracts.enterprise_reviews import OpenReviewListResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_CHANGES, error_response
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter()
_ELSEWHERE = error_response("This deployment holds no authority over the enterprise repository")


@router.get("/api/reviews", tags=[TAG_CHANGES], summary="List the open reviews of the enterprise repository",
    response_model=OpenReviewListResponse,
    responses={**READ_RESPONSES, 409: _ELSEWHERE},
    operation_id="changes_list_reviews")
def list_reviews(page: PageQuery) -> dict[str, Any]:
    """One page of the open review branches, as last fetched, each with what it changes against upstream."""
    try:
        root = reviewed_repository()
    except NoEnterpriseAuthority as elsewhere:
        # A statement about this deployment, which nothing in the request can change: `not_configured`.
        raise ApiError(409, "not_configured", str(elsewhere), NotConfiguredDetails(
            capability="enterprise-authority",
            remedy="Read the reviews on the deployment that serves the enterprise repository in admin mode.",
        )) from elsewhere
    cut = page_after(open_reviews(root), key=review_position, limit=page.limit, cursor=page.cursor)
    return {**page_body(cut), "items": [review_row(review) for review in cut.items]}
