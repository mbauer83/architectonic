"""Canonical route policy for the review of what engagements propose to the enterprise repository.

Read and decided on the deployment that holds authority over the enterprise repository, by its enterprise
maintainers. A review is addressed by its id, the branch name without its working-branch prefix: the branch is
the unit a submission publishes.
"""

from __future__ import annotations

from src.application.response_contract import ITEM, PAGE
from src.infrastructure.rest.route_policy._types import TYPED, RouteRow

_REVIEW = ("review_id",)

REVIEW_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/reviews", "collection", "changes_list_reviews", TYPED,
        cache_directive="no-cache", response=PAGE, timeout_class="derived-graph",
    ),
    RouteRow(
        "GET", "/api/reviews/{review_id}", "detail", "changes_read_review", TYPED,
        identity_parameters=_REVIEW, cache_directive="no-cache", response=ITEM, timeout_class="derived-graph",
    ),
)
