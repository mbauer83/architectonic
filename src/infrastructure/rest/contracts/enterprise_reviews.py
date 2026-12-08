"""Response contracts for the open reviews of the enterprise repository."""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class ReviewedField(Closed):
    """One field a review branch changes. Both sides null where the value has no single line to show."""

    field: str
    #: What upstream (`origin/main`) says now.
    before: str | None
    #: What the branch would make it say.
    after: str | None


class ReviewedChangeSummary(Closed):
    """One artifact a review branch adds, changes or removes, by its name."""

    artifact_id: str
    name: str
    kind: Literal["entity", "document", "diagram"]
    status: Literal["added", "changed", "removed"]
    fields: list[ReviewedField]


class OpenReviewSummary(Closed):
    """One open review branch on the enterprise remote, as last fetched, and what it changes."""

    branch: str
    tip: str
    changes: list[ReviewedChangeSummary]


class OpenReviewListResponse(PageEnvelope):
    """One page of the open reviews, by branch."""

    items: list[OpenReviewSummary]
