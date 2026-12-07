"""The lifecycle and health of an enterprise repository working branch."""

from dataclasses import dataclass
from typing import Literal

from src.application.mutation_authorization import SyncHealthReason
from src.domain.submission_phase import SubmissionPhase

EnterpriseSyncStatus = Literal["synced", "accumulating", "pending"]


@dataclass(frozen=True)
class SyncHealthRecord:
    reason: SyncHealthReason
    message: str
    observed_at: str


@dataclass(frozen=True)
class EnterpriseSyncState:
    status: EnterpriseSyncStatus = "synced"
    branch: str | None = None  # e.g. "arch/work-20260425-143012"
    branch_tip: str | None = None  # commit SHA recorded at push time
    pushed_at: str | None = None  # ISO-8601 timestamp of push
    commits_behind: int = 0  # commits on origin/main not yet on working branch
    health: SyncHealthRecord | None = None
    #: The submission in flight, if one is. Written *before* the push and resolved afterwards by
    #: comparing the remote ref against the commit it expected — see `domain/submission_phase.py`.
    #: `None` is the ordinary state: no submission is in progress.
    submission: SubmissionPhase | None = None
    #: A branch that has been replaced but whose remote ref is still published, because a reviewer
    #: may be looking at it. Two named roles rather than a list: there is one branch work goes to and
    #: at most one awaiting retirement. Held until the replacement is confirmed, or an
    #: abandon-then-create ordering would delete a reviewed branch before its successor existed.
    superseded_branch: str | None = None

    def is_synced(self) -> bool:
        return self.status == "synced"

    def is_accumulating(self) -> bool:
        return self.status == "accumulating"

    def is_pending(self) -> bool:
        return self.status == "pending"

    @property
    def is_blocked(self) -> bool:
        return self.health is not None
