"""The rejections this engagement is shown, the ones it dismissed, and taking one's promotions back.

Read from the decision records the enterprise checkout last fetched; a decision is this engagement's when it
names the engagement, or when the review it decided is a branch this deployment published. Which notices were
dismissed is the deployment's own runtime state for the engagement (`.arch/`), never repository content: a
dismissal is not a fact about the model, and it expires with the notice.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.change_notices import ChangeNotice, notices
from src.application.modeling.proposal_standing import proposal_target
from src.application.modeling.proposed_change import PROPOSED_CHANGE_TYPE
from src.application.modeling.review_units import DecisionRecord
from src.config.reviews_settings import rejection_notice_days
from src.domain.repository.repo_layout import RUNTIME_STATE_DIR
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import local_ref_exists
from src.infrastructure.write.artifact_write.boundary import engagement_id_from_repo_root
from src.infrastructure.write.artifact_write.promotion_take_back import (
    TakeBackReport,
    references_awaiting_take_back,
    take_back_promotions,
)

_DISMISSED = "dismissed-change-notices.json"


class NoSuchNotice(LookupError):
    """No notice shown to this engagement has the id asked for."""


def shown_notices(
    repo: ArtifactRepository, engagement: str | None, *, now: datetime | None = None,
) -> tuple[ChangeNotice, ...]:
    """The rejections of this engagement's work it is still shown."""
    enterprise, root = repo.enterprise_root, _engagement_root(repo)
    if enterprise is None or root is None:
        return ()
    targets = _targets_of_changes(repo)
    return notices(
        recorded_decisions(enterprise), is_ours=lambda decision: _is_ours(enterprise, engagement, decision),
        dismissed=_dismissed(root), now=now or datetime.now(UTC), days=rejection_notice_days(),
        recorded_as_change=lambda artifact_id: artifact_id in targets,
    )


def shown_notice(repo: ArtifactRepository, engagement: str | None, notice_id: str) -> ChangeNotice:
    """The notice shown to the engagement under `notice_id`; `NoSuchNotice` where none is."""
    shown = next((one for one in shown_notices(repo, engagement) if one.notice_id == notice_id), None)
    if shown is None:
        raise NoSuchNotice(f"No notice '{notice_id}' is shown to this engagement.")
    return shown


def clear_notice(repo: ArtifactRepository, engagement: str | None, notice_id: str) -> ChangeNotice:
    """Dismiss a notice for the engagement, answering it as it was; `NoSuchNotice` where none is shown."""
    shown = shown_notice(repo, engagement, notice_id)
    root = _engagement_root(repo)
    if root is None:
        raise NoSuchNotice(f"No notice '{notice_id}' is shown to this engagement.")
    path = root / RUNTIME_STATE_DIR / _DISMISSED
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(_dismissed(root) | {notice_id})), encoding="utf-8")
    return shown


def take_back_shown_notice(
    repo: ArtifactRepository, engagement: str | None, notice_id: str, *, dry_run: bool = True,
) -> TakeBackReport:
    """Take the rejected promotions of the notice shown under `notice_id` back, and dismiss the notice where
    that leaves nothing on it: a notice whose every artifact is the engagement's again has nothing to tell.
    A notice that also names a rejected change, or a promotion that could not be taken back, stays."""
    report = take_back_promotions(repo, shown_notice(repo, engagement, notice_id), dry_run=dry_run)
    if report.executed and report.notice_dismissed:
        clear_notice(repo, engagement, notice_id)
    return report


def awaiting_take_back(repo: ArtifactRepository, engagement: str | None) -> dict[str, str]:
    """Every reference a rejected promotion can still be taken back from, with the notice that offers it: what
    a shown notice's take-back would remove. A reference to work that can come back is not a broken one."""
    return {
        reference: notice.notice_id
        for notice in shown_notices(repo, engagement)
        for reference in references_awaiting_take_back(repo, notice)
    }


def awaiting_take_back_in(
    engagement_root: Path, enterprise_root: Path, engagement: str | None = None,
) -> dict[str, str]:
    """`awaiting_take_back` for the engagement checked out at `engagement_root`, named `engagement` where it
    is served under a name and by its directory otherwise: for a command given two directories."""
    repo = ArtifactRepository(combined_artifact_index(engagement_root, enterprise_root), scope=UNRESTRICTED)
    return awaiting_take_back(repo, engagement or engagement_id_from_repo_root(engagement_root))


def _engagement_root(repo: ArtifactRepository) -> Path | None:
    return next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)


def _dismissed(root: Path) -> frozenset[str]:
    path = root / RUNTIME_STATE_DIR / _DISMISSED
    try:
        stated = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset()
    return frozenset(str(one) for one in stated) if isinstance(stated, list) else frozenset()


def _is_ours(enterprise: Path, engagement: str | None, decision: DecisionRecord) -> bool:
    return (bool(engagement) and decision.engagement == engagement) or local_ref_exists(
        enterprise, f"{WORKING_BRANCH_PREFIX}{decision.review_id}",
    )


def _targets_of_changes(repo: ArtifactRepository) -> frozenset[str]:
    """Every enterprise artifact this engagement recorded a change against, whatever became of the change."""
    targets = (proposal_target(record) for record in repo.list_entities(artifact_type=PROPOSED_CHANGE_TYPE))
    return frozenset(target for target in targets if target)
