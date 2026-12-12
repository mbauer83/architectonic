"""Request and response contracts for deciding a review of the enterprise repository: accept and reject."""

from __future__ import annotations

from pydantic import Field

from src.infrastructure.rest.contracts.enterprise_reviews import ChangeKeyResponse, ChangeKindName
from src.infrastructure.rest.contracts.wire_shape import Closed


class ChangeChoice(Closed):
    """A change as the caller read it: its kind, its id, and its digest then. A change whose digest has moved
    since is refused (`review_moved`), so nothing is decided that the caller did not see."""

    kind: ChangeKindName
    artifact_id: str
    digest: str


class AcceptChangesRequest(Closed):
    """The changes to accept, and how."""

    changes: list[ChangeChoice] = Field(min_length=1)
    #: Include what the chosen changes need. Off by default: a caller states what it accepts, and a selection
    #: missing a need is refused naming it (`needs_missing`).
    include_needed: bool = False
    #: Said in the commit on `main`, below its subject.
    note: str = ""
    #: Build and verify the commit without pushing it or recording anything.
    dry_run: bool = False
    #: Relations an entity accepted here owns, rejected in the same act rather than accepted with it. Without
    #: this, accepting an owner while one of its open relations is left out is refused (`relation_split`).
    drop_relations: list[ChangeChoice] = Field(default_factory=list)


class DecidedChangeSummary(ChangeKeyResponse):
    """One change a decision took: to `main` for an accept, off the review for a rejection."""

    name: str
    status: str
    #: Whether an accept took it because a chosen change needs it, rather than because it was chosen.
    included: bool


class AcceptChangesResponse(Closed):
    """What an accept did, or with `dry_run` would do."""

    review_id: str
    dry_run: bool
    #: The `main` the commit was built on.
    main: str
    #: The commit on `main`; null for a dry run.
    commit: str | None
    #: The decision recording it; null for a dry run.
    decision_id: str | None
    #: Whether nothing is left open on the review, so its branch was deleted.
    closed: bool
    accepted: list[DecidedChangeSummary]
    #: The relations dropped explicitly: rejected in the same act, and named in the proposer's notice.
    dropped: list[DecidedChangeSummary]
    #: The decision recording the dropped relations' rejection; null for a dry run or where none was dropped.
    dropped_decision_id: str | None


class RejectChangesRequest(Closed):
    """Everything open on the review, as the caller read it, and why it is rejected."""

    remainder: list[ChangeChoice] = Field(min_length=1)
    #: Shown to the proposing engagement. Required: blank is refused (`reason_required`).
    reason: str


class RejectChangesResponse(Closed):
    """What a rejection decided."""

    review_id: str
    decision_id: str
    closed: bool
    rejected: list[DecidedChangeSummary]
