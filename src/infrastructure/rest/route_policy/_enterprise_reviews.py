"""Canonical route policy for the review of what engagements propose to the enterprise repository.

Read and decided on the deployment that holds authority over the enterprise repository, by its enterprise
maintainers. A review is addressed by its branch: the branch is the unit a submission publishes.
"""

from __future__ import annotations

from src.application.response_contract import PAGE
from src.infrastructure.rest.route_policy._types import TYPED, RouteRow

REVIEW_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/reviews", "collection", "changes_list_reviews", TYPED,
        cache_directive="no-cache", response=PAGE, timeout_class="derived-graph",
    ),
)
