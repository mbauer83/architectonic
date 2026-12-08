"""The reviews of the enterprise repository, on the deployment that holds authority over it.

An enterprise maintainer reads here what engagements have proposed: each review with anything left to decide,
and per change where it stands, what it needs, and per field what `main` says beside what the branch would make
it say.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter

from src.application.modeling.review_read import review_detail_row, review_list_row, review_position
from src.application.response_shaping import page_body
from src.domain.paging import page_after
from src.infrastructure.enterprise_review.authority import NoEnterpriseAuthority, reviewed_repository
from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review, read_reviews
from src.infrastructure.rest.contracts.enterprise_reviews import OpenReviewListResponse, ReviewResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_CHANGES, error_response
from src.infrastructure.rest.routers._paging import PageQuery

router = APIRouter()
ELSEWHERE = error_response("This deployment holds no authority over the enterprise repository")


def authority() -> Path:
    """The enterprise checkout reviews are decided in, or the `not_configured` refusal every review route gives."""
    try:
        return reviewed_repository()
    except NoEnterpriseAuthority as elsewhere:
        # A statement about this deployment, which nothing in the request can change: `not_configured`.
        raise ApiError(409, "not_configured", str(elsewhere), NotConfiguredDetails(
            capability=elsewhere.capability, remedy=elsewhere.remedy,
        )) from elsewhere


@router.get("/api/reviews", tags=[TAG_CHANGES], summary="List the open reviews of the enterprise repository",
    response_model=OpenReviewListResponse,
    responses={**READ_RESPONSES, 409: ELSEWHERE},
    operation_id="changes_list_reviews")
def list_reviews(page: PageQuery) -> dict[str, Any]:
    """One page of the reviews with anything left to decide, as last fetched, oldest submission first."""
    cut = page_after(read_reviews(authority()), key=review_position, limit=page.limit, cursor=page.cursor)
    return {**page_body(cut), "items": [review_list_row(review) for review in cut.items]}


@router.get("/api/reviews/{review_id}", tags=[TAG_CHANGES], summary="Read one review of the enterprise repository",
    response_model=ReviewResponse,
    responses={**READ_RESPONSES, 409: ELSEWHERE},
    operation_id="changes_read_review")
def get_review(review_id: str) -> dict[str, Any]:
    """One review read where it forked, at its tip and against `main` now: each change with its standing, what
    it needs and what needs it, and every decision recorded on it."""
    try:
        return review_detail_row(read_review(authority(), review_id))
    except NoSuchReview as missing:
        raise ApiError(404, "not_found", str(missing)) from missing
