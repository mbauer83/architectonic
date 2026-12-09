"""Response contracts for the reviews of the enterprise repository."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed

ChangeKindName = Literal["entity", "relation", "document", "diagram", "icon", "file"]
StandingName = Literal["open", "upstream", "moved_upstream", "accepted", "rejected"]


class ReviewedField(Closed):
    """One field a review branch changes. Both sides null where the value has no single line to show."""

    field: str
    #: What upstream (`origin/main`) says now.
    before: str | None
    #: What the branch would make it say.
    after: str | None


class ChangeKeyResponse(Closed):
    """Which change: its kind and the id the index records it under (a path, for a repository file)."""

    kind: ChangeKindName
    artifact_id: str


class ReviewedChangeSummary(ChangeKeyResponse):
    """One change a review branch makes since it forked, by its name, with where it stands."""

    name: str
    status: Literal["added", "changed", "removed"]
    standing: StandingName
    #: What the change is on the branch: a decision names it, and an accept or reject repeats it.
    digest: str
    fields: list[ReviewedField]


class ReviewedChange(ReviewedChangeSummary):
    """One change, with the changes it needs, those that need it, and those it moves together with."""

    needs: list[ChangeKeyResponse]
    needed_by: list[ChangeKeyResponse]
    moves_with: list[ChangeKeyResponse]
    #: Why it cannot be accepted; null where it can.
    blocked_by: str | None


class StandingCounts(Closed):
    """How many of a review's changes stand where."""

    open: int = Field(description="Changes that remain open and have not moved upstream.")
    moved_upstream: int = Field(description="Undecided changes that moved upstream. Add to open for the remainder.")
    accepted: int
    rejected: int
    upstream: int


class DecidedChangeResponse(ChangeKeyResponse):
    """One change a decision names, at the digest it decided."""

    name: str
    digest: str


class ReviewDecisionResponse(Closed):
    """One decision recorded on a review."""

    decision_id: str
    verdict: Literal["accept", "reject"]
    decided_by: str
    decided_at: str
    #: Why the changes were rejected; null for an acceptance.
    reason: str | None
    #: The commit an acceptance made on `main`; null for a rejection.
    commit: str | None
    changes: list[DecidedChangeResponse]


class ReviewSummaryFields(Closed):
    """What both the list and a review's own read say of a review."""

    review_id: str
    branch: str
    tip: str
    #: The engagement the branch's commits name; empty where none does.
    engagement: str
    #: Who asked for the branch's latest commit that says; empty where none does.
    submitted_by: str
    submitted_at: str = Field(description="Review tip commit time in UTC, or empty when unavailable.")
    counts: StandingCounts
    #: How many changes of each kind.
    kinds: dict[str, int]


class OpenReviewSummary(ReviewSummaryFields):
    """One open review on the enterprise remote, as last fetched, and what it changes."""

    changes: list[ReviewedChangeSummary]


class OpenReviewListResponse(PageEnvelope):
    """One page of the reviews with anything left to decide, oldest submission first."""

    items: list[OpenReviewSummary]


class ReviewResponse(ReviewSummaryFields):
    """One review read on three sides: where it forked, its tip, and `main` now."""

    main: str
    base: str
    changes: list[ReviewedChange]
    decisions: list[ReviewDecisionResponse]
