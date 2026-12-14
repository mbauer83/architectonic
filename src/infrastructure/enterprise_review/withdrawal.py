"""Withdrawing the enterprise working branch, and taking back the promotions it carried, in one act.

A withdrawal discards every enterprise change not yet merged. Where a promotion is among them, the engagement
holds a reference to a copy that is about to stop existing, and no longer holds the original. So the act that
discards the branch takes those promotions back, through take-back's owner (`take_back_promotions`), in this
order: the branch's changes are read while the branch is there (`working_branch_changes`), the branch is
abandoned, and each promotion is restored from the tip it was at — a commit the checkout still holds after its
branch is gone.

The answer names each promotion taken back and each it could not restore, with the reason. A dry run names the
promotions a withdrawal would take back, and does nothing.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.modeling.change_notices import RejectedAs
from src.application.modeling.review_units import DecidedChange
from src.infrastructure.enterprise_review.reviews import working_branch_changes
from src.infrastructure.git import enterprise_branch_lifecycle, enterprise_sync_state
from src.infrastructure.git.git_repository_state import commit_of
from src.infrastructure.write.artifact_write.integration_cleanup import settle_after_a_withdrawal
from src.infrastructure.write.artifact_write.promotion_take_back import (
    as_put_forward,
    rejected_promotions_of,
    take_back_promotions,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WithdrawnBranch:
    """A working branch withdrawn before any review: the subject of a take-back with no rejection behind it."""

    branch: str
    tip: str
    rejected: tuple[tuple[DecidedChange, RejectedAs], ...]

    @property
    def subject_id(self) -> str:
        return self.branch

    @property
    def rejected_at(self) -> datetime | None:
        """None: a branch is withdrawn now, and every reference held for what it carries is its own."""
        return None


@dataclass(slots=True)
class Withdrawal:
    """What a withdrawal discarded, and what became of the promotions among the changes it discarded."""

    dry_run: bool
    discarded_branch: str | None = None
    #: Each promotion the withdrawal takes back — or, in a dry run, would: its artifact id, kind and name.
    promotions_to_take_back: list[dict[str, str]] = field(default_factory=list)
    #: Each promotion taken back, as a take-back answers it.
    taken_back: list[dict[str, object]] = field(default_factory=list)
    #: Each promotion, or part of one, that could not be restored, with the reason: named, never lost silently.
    not_taken_back: list[dict[str, str]] = field(default_factory=list)

    def row(self) -> dict[str, object]:
        return asdict(self)


def withdraw_enterprise_changes(
    repo: ArtifactRepository | None, enterprise_root: Path, *, dry_run: bool,
) -> Withdrawal:
    """Discard the enterprise working branch and take back the promotions on it; or, in a dry run, say which
    promotions that would take back. `ValueError` where there is nothing to discard."""
    state = enterprise_sync_state.load(enterprise_root)
    if state.is_synced():
        raise ValueError("Nothing to discard: the enterprise repository has no working branch.")
    withdrawn = _withdrawn(repo, enterprise_root, state.branch)
    answer = Withdrawal(dry_run=dry_run, promotions_to_take_back=_named(repo, withdrawn))
    if dry_run:
        answer.discarded_branch = state.branch
        return answer
    answer.discarded_branch = enterprise_branch_lifecycle.abandon_enterprise_branch(enterprise_root)
    settle_after_a_withdrawal(repo)
    if repo is not None and withdrawn is not None and answer.promotions_to_take_back:
        _take_back(repo, withdrawn, answer)
    return answer


def _withdrawn(repo: ArtifactRepository | None, enterprise_root: Path, branch: str | None) -> WithdrawnBranch | None:
    """The working branch as a take-back reads it, its changes read before it goes; None where there is no
    engagement to take anything back into, or the branch's changes cannot be told."""
    if repo is None or not branch:
        return None
    tip, changes = commit_of(enterprise_root, branch), working_branch_changes(enterprise_root, branch)
    if tip is None or changes is None:
        return None
    return WithdrawnBranch(branch, tip, as_put_forward(repo, changes))


def _named(repo: ArtifactRepository | None, withdrawn: WithdrawnBranch | None) -> list[dict[str, str]]:
    if repo is None or withdrawn is None:
        return []
    promotions = rejected_promotions_of(repo, withdrawn)
    return [
        *({"artifact_id": one.artifact_id, "kind": one.change.key.kind, "name": one.change.name}
          for one in promotions.added),
        *({"artifact_id": one.artifact_id, "kind": "entity", "name": one.reference.name}
          for one in promotions.matched),
    ]


def _take_back(repo: ArtifactRepository, withdrawn: WithdrawnBranch, answer: Withdrawal) -> None:
    try:
        report = take_back_promotions(repo, withdrawn, dry_run=False)
    except Exception as exc:  # noqa: BLE001 — the branch is gone whatever happens here; the answer says what is left
        logger.exception("Could not take back the promotions of withdrawn branch %s", withdrawn.branch)
        answer.not_taken_back.extend(
            {"artifact_id": one["artifact_id"], "reason": f"taking it back failed ({type(exc).__name__}); the "
             "server's log has the detail, and the promotion can be taken back from its notice"}
            for one in answer.promotions_to_take_back
        )
        return
    answer.taken_back = [asdict(one) for one in report.taken_back] if report.executed else []
    answer.not_taken_back.extend(report.skipped)
    answer.not_taken_back.extend(
        {"artifact_id": one.artifact_id, "relation": lost["connection_id"], "reason": lost["reason"]}
        for one in report.taken_back for lost in one.not_restored
    )
    if not report.executed:
        answer.not_taken_back.extend(
            {"artifact_id": one["artifact_id"], "reason": "restoring it would leave the repository invalid: "
             + "; ".join(report.verification_errors)}
            for one in answer.promotions_to_take_back
        )
