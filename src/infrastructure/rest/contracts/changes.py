"""Response contracts for the local changes this repository is holding.

A change row names the promoted artifact: its id and what it is called. Not the local reference
standing for it — that is machinery, excluded from every list and every search, and a row publishing
one invited a client to link it. The artifact a reader knows is the promoted one, which is what
search returns and what they edited.
"""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class FieldDivergence(Closed):
    """One field of a stale change: what it asks for, and what the artifact says now.

    Both null where the value has no single line to show — a properties table, an attribute-type
    map. Naming the field as diverging is still worth saying; rendering a structured value here
    would be a second, worse spelling of what the artifact view already draws.
    """

    field: str
    proposed: str | None
    current: str | None
    #: Whether the artifact changed this field to something else after the change was written,
    #: which is what a rebase reports as a conflict. False where no base was recorded for the field.
    moved_upstream: bool


class ChangeRejection(Closed):
    """Why a reviewer rejected a change, who decided, and when: kept after the engagement's notice goes."""

    reason: str
    decided_by: str
    decided_at: str


class ChangeSummary(Closed):
    """One local change: what it changes, what it says, and where it stands."""

    #: The change's own id. What a caller names to discard it — two changes against one artifact are
    #: ordinary, so the artifact is not enough to identify one.
    artifact_id: str
    target_id: str
    target_name: str
    kind: Literal["entity", "document", "diagram"]
    changed_fields: list[str]
    state: Literal["draft", "submitted", "rejected"]
    #: `stale` means the enterprise artifact has moved since this was written. Computed on read, so
    #: it is never a claim the file makes about the world.
    condition: Literal["current", "stale", "conflicting"]
    #: What the change asks for beside what the artifact says now. Empty unless the change is
    #: stale: on a current one the two agree, and a value shown beside itself is noise.
    divergence: list[FieldDivergence]
    #: The reviewer's decision, on a `rejected` change; null on every other.
    rejection: ChangeRejection | None


class ChangeListResponse(PageEnvelope):
    """One page of the live changes and the rejected ones, ordered by the artifact each one changes."""

    items: list[ChangeSummary]


class ChangeDiscardedResponse(Closed):
    """What a discard did.

    The record is kept and moved to a terminal state rather than deleted: a change that was submitted
    has been seen by someone, and its disappearance would be indistinguishable from it never having
    existed. `discarded` is false when the change was already terminal, which is not an error.
    """

    artifact_id: str
    discarded: bool
    state: Literal["abandoned"]


class RebasedChange(Closed):
    """Where one change stood when the rebase rehearsed it, and what was done about it.

    `outcome` is `change_rebase`'s own vocabulary, and `reason` is what an author reads — for a
    conflict it is the verifier's refusal verbatim, because a second wording of a refusal is a
    second vocabulary for the same thing.
    """

    artifact_id: str
    target_id: str
    outcome: Literal["clean", "superseded", "conflicting"]
    reason: str
    #: Whether the change now records the revision it was just proven against. True only for a clean
    #: outcome, and only where the artifact's current revision could be read.
    restamped: bool


class ChangeRebasedResponse(Closed):
    """What the rehearsal concluded. Nothing is written for a superseded or conflicting change."""

    changes: list[RebasedChange]
    #: The replacement branch a set already under review was republished on. None where there was
    #: no published branch to replace, which is every rebase of a draft.
    republished_branch: str | None
    summary: str


class ChangeSubmitRequest(Closed):
    """The changes to submit, in the order they are to be replayed.

    Ordered because replay order decides the result where two changes touch one artifact, and the
    order is the caller's to state rather than the server's to infer from filesystem or timestamps —
    the same submission would otherwise produce different content on different machines.
    """

    artifact_ids: list[str]


class ChangeSubmittedResponse(Closed):
    """What reached the reviewer, and what was marked.

    `pushed_now` is false on a converging retry, where the remote already carried the commit this
    submission published — which is a success, not a repeat.
    """

    branch: str
    commit: str
    submitted: list[str]
    pushed_now: bool
    summary: str
    #: The platform's page for opening a pull request from ``branch``; null where the remote is not a
    #: platform this backend knows how to link to (see ``review_link``).
    review_url: str | None = None
