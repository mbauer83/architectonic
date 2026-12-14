"""Mutation-authorization contract: intents, targets, health, snapshots, ports.

Every architecture-repository mutation carries a closed intent and a typed target.
A pure policy (``mutation_policy``) decides each request against an immutable
per-operation snapshot of workspace authority state, composed fresh by a provider —
authority is never cached. Infrastructure adapters implement the provider and
executor ports; they are wired only at composition roots.

The sync-health reason vocabulary is owned here, inward: the persisted sync-state
aggregate only serializes it.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, TypeVar

_T = TypeVar("_T")

MutationIntent = Literal[
    "engagement_authoring",
    "enterprise_admin_authoring",
    "promotion",
    "enterprise_save",
    "enterprise_submit",
    "enterprise_discard",
    "enterprise_proposal",
    "enterprise_review",
    "maintenance",
]

SyncHealthReason = Literal[
    "fetch_failed",
    "upstream_missing",
    "diverged",
    "sync_state_unknown",
    "state_file_corrupt",
    "repository_uninitialized",
]

#: Every reason a repository mutation can be refused, in one place.
#:
#: It was in three. This alias, ``mutation_gate.BlockReason`` and the ``GateBlock`` below each
#: declared the same two-value vocabulary — the same two values, one of them in a different order,
#: under three names — because the gate, the policy and the delivery layer each needed to name a
#: refusal and each named it where it stood. A fourth place, a set of bare strings in the REST layer,
#: decided which of them were retryable.
DenialCode = Literal[
    "read_only",
    "sync_in_progress",
    "sync_health",
    "target_not_engagement_root",
    "target_not_enterprise_root",
    "enterprise_target_forbidden",
    "admin_mode_required",
    "target_shape_mismatch",
]

#: The subset the workspace gate itself can raise: it holds the lock, so it knows only that writing
#: is blocked and why, not anything about the target.
GateBlock = Literal["read_only", "sync_in_progress"]

#: Whether a refusal means "try again" or "no". A property of the reason, declared beside it and
#: typed against it, so a member that is not a reason is a type error rather than a string nobody
#: checks. `sync_health` is retryable because the health overlay clears when the remote recovers.
RETRYABLE_DENIALS: frozenset[DenialCode] = frozenset({
    "read_only",
    "sync_in_progress",
    "sync_health",
})


def is_retryable(code: DenialCode) -> bool:
    """Whether a caller refused for ``code`` should try the write again."""
    return code in RETRYABLE_DENIALS


@dataclass(frozen=True)
class SyncHealth:
    """Enterprise sync health overlay: healthy unless a closed reason is set.

    A dirty working tree is lifecycle state, never a health reason — resolving it
    (``enterprise_save``) must stay authorized.
    """

    reason: SyncHealthReason | None = None
    message: str = ""

    @property
    def blocked(self) -> bool:
        return self.reason is not None


@dataclass(frozen=True)
class RepositoryWrite:
    """Single-root mutation target: authoring, admin authoring, save, submit,
    maintenance. Bulk operations authorize the LIVE destination root here, never
    a staging directory."""

    root: Path


@dataclass(frozen=True)
class PromotionWrite:
    """Promotion writes into the live enterprise destination from an engagement source."""

    source_root: Path
    destination_root: Path


@dataclass(frozen=True)
class DiscardWrite:
    """Enterprise branch discard: ``pending_remote`` marks the remote-touching
    variant (deleting a pushed review branch), distinguishable from local-only
    branch discard for health-fault authorization."""

    root: Path
    pending_remote: bool


@dataclass(frozen=True)
class ProposalWrite:
    """A proposed change to a promoted artifact, which touches both repositories at once.

    The proposal's own state is recorded in the engagement repository — the only one a non-admin
    deployment may write — while the branch carrying it is pushed to, or deleted from, the
    enterprise one. Both roots are named in a single target for the same reason `PromotionWrite`
    names two: one authorisation over one root cannot cover both, and splitting it into two requests
    invites the wrong order. Withdrawing a submitted proposal under a remote fault would mark it
    terminal locally and then fail to delete the pushed branch, leaving a review branch alive that
    nothing observes, because the proposal is terminal and the branch is the reviewer's.

    Not `PromotionWrite` widened. Promotion copies an engagement artifact into enterprise as new
    content; a proposal re-applies a recorded edit to an artifact already there, on a working branch
    nobody has merged, and cannot create one. One shape meaning two things would pass every policy
    test there is, because those assert that the intents behave, not that a wrong one is refused.
    """

    source_root: Path
    destination_root: Path


MutationTarget = RepositoryWrite | PromotionWrite | DiscardWrite | ProposalWrite


@dataclass(frozen=True)
class MutationRequest:
    """One mutation to authorize: a closed intent plus its typed target."""

    intent: MutationIntent
    target: MutationTarget


@dataclass(frozen=True)
class MutationAllowed:
    pass


@dataclass(frozen=True)
class MutationDenied:
    code: DenialCode
    message: str
    health_reason: SyncHealthReason | None = None


MutationDecision = MutationAllowed | MutationDenied


class MutationRejected(Exception):
    """Raised by the executor when the policy denies a mutation request."""

    def __init__(self, denial: MutationDenied) -> None:
        self.denial = denial
        super().__init__(denial.message)


@dataclass(frozen=True)
class AuthorizationSnapshot:
    """Immutable per-operation authority state.

    Roots are canonically resolved by the provider; ``gate_block`` is the live
    workspace-gate state at snapshot time; ``sync_health`` is the persisted
    enterprise health overlay.
    """

    engagement_root: Path | None
    enterprise_root: Path | None
    admin_mode: bool
    read_only: bool
    gate_block: GateBlock | None
    sync_health: SyncHealth


class AuthorizationSnapshotProvider(Protocol):
    """Composes a fresh immutable snapshot for every authorization check."""

    def snapshot(self) -> AuthorizationSnapshot: ...


class MutationExecutor(Protocol):
    """The only way any interface executes an architecture-repository mutation.

    Implementations authorize against a fresh snapshot, submit ONCE to the shared
    single-worker queue, re-check a fresh snapshot inside the worker, acquire the
    workspace write gate exactly once around the operation, and surface denials
    as ``MutationRejected``.
    """

    def submit(
        self, request: MutationRequest, operation: Callable[[], _T], *, operation_name: str,
        operation_id: str | None = None,
    ) -> Future[_T]:
        """`operation_id` is the catalogue's id of what the job performs, which the job is bound to and its
        journalled writes name; `operation_name` stands for it where an interface has none to give."""
        ...

    def run(
        self, request: MutationRequest, operation: Callable[[], _T], *, operation_name: str,
        operation_id: str | None = None,
    ) -> _T: ...
