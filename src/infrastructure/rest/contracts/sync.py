"""Response contracts for the git-sync operations.

Four operations move work between the working tree, the engagement remote and the enterprise review
branch: save engagement, save enterprise, submit enterprise, withdraw enterprise. Each reports
something different — a commit, a branch, a discarded branch — and this module says which.

**Four contracts, not the one the manifest first named.** ``SyncOperationResponse`` was a placeholder
for a DTO nobody had written, and writing it as declared would have produced a model whose only
guaranteed field is ``ok``, with seven optionals covering four unrelated outcomes. A caller could not
tell from the type whether to read ``commit``, ``branch`` or ``discarded_branch``, which is the
"documents an object and promises nothing" problem in a thinner disguise — the exact thing the
response-contract work exists to remove. So the manifest's four rows now name four contracts. That is
a refinement of a Phase 0 placeholder rather than a change of direction: the plan itself prefers a
discriminated union for ``/completeness`` where the shapes genuinely differ, and they genuinely differ
here.

Every field below is one the handlers in ``routers/sync.py`` actually return;
``test_sync_operation_contracts.py`` holds each contract against its handler's returns.
"""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.change_notices import TakenBackPromotion
from src.infrastructure.rest.contracts.wire_nulls import NullsOmitted
from src.infrastructure.rest.contracts.wire_shape import Closed


class _SyncOutcome(NullsOmitted):
    """``ok`` is on every sync response, and it is the only thing all four share.

    The null-omitting policy is declared once here, for the whole surface, rather than on the one
    contract that currently has optional fields. Vacuous for the other three — a model with no
    optionals has nothing to omit — and it means a field added to any of them later inherits the
    surface's answer instead of raising the question again. The fitness function requires every route
    serving a marked DTO to declare ``response_model_exclude_none``, which is what keeps the claim and
    the routes from drifting apart.

    Retained even though a non-``ok`` outcome is an HTTP error rather than ``ok: false``: the GUI's
    sync surfaces branch on it, and removing it from the wire to tidy the model would be a breaking
    change made for the model's benefit rather than the caller's.
    """

    ok: bool


class EngagementSaveResponse(_SyncOutcome):
    """A commit on the engagement repository, optionally pushed.

    ``pushed`` echoes the request because the two outcomes are operationally different — a local
    commit is recoverable by the author alone, a pushed one is visible to everyone — and a caller that
    asked to push needs confirmation that it happened rather than an assumption that it did.
    """

    commit: str
    pushed: bool
    message: str


class EnterpriseSaveResponse(_SyncOutcome):
    """A commit on the enterprise working branch. No ``pushed``: enterprise work is published by
    ``submit``, which is a separate operation with its own review semantics."""

    commit: str
    message: str


class EnterpriseSubmitResponse(_SyncOutcome):
    """The review branch the enterprise work is now on.

    ``already_submitted`` distinguishes "I pushed it just now" from "it was already pending", which is
    why submitting twice is safe: the second call reports the existing branch and the time it was
    pushed rather than failing or creating a second one. Both are absent on a first submission, under
    the null-omitting policy, so their presence *is* the signal.
    """

    branch: str
    already_submitted: bool | None = None
    pushed_at: str | None = None
    #: The platform's page for opening a pull request from ``branch``; absent where the remote is not
    #: a platform this backend knows how to link to (see ``review_link``).
    review_url: str | None = None


class WithdrawnPromotion(NullsOmitted):
    """A promotion among the changes a withdrawal discards, which it takes back."""

    artifact_id: str
    kind: str
    name: str


class NotTakenBack(NullsOmitted):
    """A promotion a withdrawal could not take back, or a relation of one it could not restore, and why."""

    artifact_id: str
    reason: str
    relation: str | None = None


class EnterpriseWithdrawResponse(_SyncOutcome):
    """The branch whose pending changes were discarded.

    Named ``discarded_branch`` rather than ``branch`` because the two carry opposite news — one says
    where the work now lives, the other says what no longer exists — and a caller logging either
    should not have to know which operation it came from to read it correctly.

    A promotion among the discarded changes is taken back in the same act: the engagement's original is
    restored and its reference removed. ``promotions_to_take_back`` names them — without ``confirm``
    (answered with ``dry_run``), before anything is done; ``taken_back`` and ``not_taken_back`` say what became of each.
    """

    discarded_branch: str
    dry_run: bool
    promotions_to_take_back: list[WithdrawnPromotion]
    taken_back: list[TakenBackPromotion]
    not_taken_back: list[NotTakenBack]


class SyncChangedArtifact(Closed):
    """One artifact with uncommitted changes, with every file change that touches it merged in.

    Merged deliberately: an entity and its outgoing-connections file are two files and one artifact, so
    a save dialog listing them separately would ask the author to reason about a file layout the rest
    of the product hides. ``changes`` names what changed within the artifact, and gains
    ``"connections"`` when the outgoing file moved.

    ``artifact_type`` is null for an artifact whose frontmatter names none — a connections-only change
    is attributed to its source entity, which this code has not read.

    ``record_type`` is the layout's kind, so it admits every kind the layout declares except a connection;
    ``tests/tools/test_unsaved_work_is_reported_wherever_it_lives.py`` holds the two lists equal.

    Two kinds are not model artifacts and are listed because a save commits them: a ``scratchpad``,
    and a ``file`` — content the layout gives no kind, such as the repository's configuration, whose
    ``artifact_id`` is its path within the repository.
    """

    artifact_id: str
    name: str
    record_type: Literal["entity", "diagram", "document", "icon", "candidate-architecture", "scratchpad", "file"]
    artifact_type: str | None
    file_status: Literal["added", "deleted", "modified"]
    changes: list[str]


class SyncChangesResponse(Closed):
    """The uncommitted changes in one repository, as the save dialog needs them.

    ``repo`` echoes which repository was read. It is a closed vocabulary because the handler branches
    on exactly one value and treats everything else as the engagement repo — so an unrecognised name
    used to be answered with the wrong repository's changes and its own name echoed back.
    """

    repo: Literal["engagement", "enterprise"]
    artifacts: list[SyncChangedArtifact]
