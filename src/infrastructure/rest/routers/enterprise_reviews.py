"""The reviews of the enterprise repository, on a deployment that can carry them out (`authority`).

An enterprise maintainer reads here what engagements have proposed: each review with anything left to decide,
and per change where it stands, what it needs, and per field what `main` says beside what the branch would make
it say.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter

from src.application.modeling.review_read import review_detail_row, review_list_row, review_position
from src.application.modeling.review_refusal import ReviewRefused
from src.application.response_shaping import page_body
from src.domain.paging import page_after
from src.infrastructure.enterprise_review.authority import ReviewNotPossibleHere, reviewed_repository
from src.infrastructure.enterprise_review.decision_rows import accept_row, chosen_changes, refusal_details, reject_row
from src.infrastructure.enterprise_review.review_accept import accept_changes
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review, read_reviews
from src.infrastructure.rest.contracts.enterprise_reviews import OpenReviewListResponse, ReviewResponse
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails, ReviewRefusalDetails
from src.infrastructure.rest.contracts.review_decisions import (
    AcceptChangesRequest,
    AcceptChangesResponse,
    RejectChangesRequest,
    RejectChangesResponse,
)
from src.infrastructure.rest.routers._openapi import (
    READ_RESPONSES,
    REMOTE_WRITE_RESPONSES,
    TAG_CHANGES,
    error_response,
)
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.state import authorized_write

router = APIRouter()
ELSEWHERE = error_response("This deployment cannot carry out a review: the details name what is missing")


def authority() -> Path:
    """The enterprise checkout reviews are decided in, or the `not_configured` refusal every review route gives."""
    try:
        return reviewed_repository()
    except ReviewNotPossibleHere as missing:
        # A statement about this deployment, which nothing in the request can change: `not_configured`.
        raise ApiError(409, "not_configured", str(missing), NotConfiguredDetails(
            capability=missing.capability, remedy=missing.remedy,
        )) from missing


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


def _refused(refused: ReviewRefused) -> ApiError:
    return ApiError(refused.status, refused.code, refused.message, ReviewRefusalDetails.model_validate(
        refusal_details(refused),
    ))


@router.post("/api/reviews/{review_id}/accept", tags=[TAG_CHANGES],
    summary="Accept a consistent selection of a review's changes into the enterprise repository",
    response_model=AcceptChangesResponse,
    responses={**REMOTE_WRITE_RESPONSES, 404: error_response("No review has that id"), 409: ELSEWHERE},
    operation_id="changes_accept_changes")
def accept_review_changes(review_id: str, body: AcceptChangesRequest) -> dict[str, Any]:
    """One new commit on `main` carrying the chosen changes, and with `include_needed` what they need; verified
    as every enterprise save is, pushed without force, and recorded as a decision. `dry_run` answers what would
    be committed and changes nothing."""
    root = authority()
    try:
        outcome = authorized_write(
            "changes_accept_changes", accept_changes, root, review_id,
            chosen_changes(change.model_dump() for change in body.changes), include_needed=body.include_needed,
            note=body.note, dry_run=body.dry_run,
            drop=chosen_changes(change.model_dump() for change in body.drop_relations),
        )
    except ReviewRefused as refused:
        raise _refused(refused) from refused
    except NoSuchReview as missing:
        raise ApiError(404, "not_found", str(missing)) from missing
    return accept_row(outcome)


@router.post("/api/reviews/{review_id}/reject", tags=[TAG_CHANGES],
    summary="Reject everything left open on a review, with a reason",
    response_model=RejectChangesResponse,
    responses={**REMOTE_WRITE_RESPONSES, 404: error_response("No review has that id"), 409: ELSEWHERE},
    operation_id="changes_reject_changes")
def reject_review_changes(review_id: str, body: RejectChangesRequest) -> dict[str, Any]:
    """Record the rejection of everything open, as the caller read it, with the reason the proposing engagement
    is shown; delete the branch, which has nothing left open."""
    root = authority()
    try:
        outcome = authorized_write(
            "changes_reject_changes", reject_changes, root, review_id,
            chosen_changes(change.model_dump() for change in body.remainder), reason=body.reason,
        )
    except ReviewRefused as refused:
        raise _refused(refused) from refused
    except NoSuchReview as missing:
        raise ApiError(404, "not_found", str(missing)) from missing
    return reject_row(outcome)
