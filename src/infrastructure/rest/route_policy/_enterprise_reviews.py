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
    RouteRow(
        # Actions on the review, not on a change: a decision carries a set, chosen consistently.
        "POST", "/api/reviews/{review_id}/accept", "operation", "changes_accept_changes", TYPED,
        identity_parameters=_REVIEW, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "POST", "/api/reviews/{review_id}/reject", "operation", "changes_reject_changes", TYPED,
        identity_parameters=_REVIEW, mutation_domain="repository", timeout_class="derived-graph",
    ),
    # The proposing engagement's side: what it is shown of the rejections of its work.
    RouteRow(
        "GET", "/api/change-notices", "collection", "changes_list_notices", TYPED,
        cache_directive="no-cache", response=PAGE,
    ),
    RouteRow(
        "DELETE", "/api/change-notices/{notice_id}", "detail", "changes_clear_notice", TYPED,
        identity_parameters=("notice_id",), mutation_domain="repository",
    ),
    RouteRow(
        # An action on the notice: every promotion it names comes back in one act.
        "POST", "/api/change-notices/{notice_id}/take-back", "operation", "changes_take_back_promotions", TYPED,
        identity_parameters=("notice_id",), mutation_domain="repository", timeout_class="derived-graph",
    ),
)
