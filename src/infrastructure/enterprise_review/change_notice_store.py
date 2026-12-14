"""The rejections this engagement is shown, the ones it dismissed, and taking one's promotions back.

Every rejection the decision records hold is the fact (`held_notices`); which of them is shown is display. Taking
back and leaving a reference alone follow the fact: dismissing a notice, or its expiry, ends neither.

Read from the decision records the enterprise checkout last fetched; a decision is this engagement's when it
names the engagement, or when the review it decided is a branch this deployment published. Which notices were
dismissed is the deployment's own runtime state for the engagement (`.arch/`), never repository content: a
dismissal is not a fact about the model, and it expires with the notice.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.change_notices import ChangeNotice, is_shown, notice_row, rejections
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
    AwaitingTakeBack,
    TakeBackReport,
    references_awaiting_take_back,
    take_back_promotions,
)

_DISMISSED = "dismissed-change-notices.json"


class NoSuchNotice(LookupError):
    """No rejection of this engagement's work the decision records hold has the id asked for."""


class NothingToTakeBack(Exception):
    """The notice names promotions, and none of them can be taken back any more: each was taken back already,
    or the engagement holds the artifact again by a later promotion. Decided here, once, for every surface:
    the act refuses (`take_back_notice`), and a listed notice says so (`ListedNotice.take_back_left`)."""

    def __init__(self, notice_id: str) -> None:
        super().__init__(
            f"Nothing on notice '{notice_id}' is left to take back: its promotions were taken back into this "
            "engagement already, or the engagement holds the artifact by a later promotion."
        )
        self.notice_id = notice_id


@dataclass(frozen=True, slots=True)
class ListedNotice:
    """A notice as it is listed: whether it is still shown, and whether any of its promotions can still be
    taken back."""

    notice: ChangeNotice
    shown: bool
    take_back_left: bool

    def row(self) -> dict[str, object]:
        """The notice as every surface answers it."""
        return notice_row(self.notice, shown=self.shown, take_back_left=self.take_back_left)


def held_notices(repo: ArtifactRepository, engagement: str | None) -> tuple[ChangeNotice, ...]:
    """Every rejection of this engagement's work the decision records still hold, shown or not."""
    enterprise = repo.enterprise_root
    if enterprise is None or _engagement_root(repo) is None:
        return ()
    targets = _targets_of_changes(repo)
    return rejections(
        recorded_decisions(enterprise), is_ours=lambda decision: _is_ours(enterprise, engagement, decision),
        days=rejection_notice_days(), recorded_as_change=lambda artifact_id: artifact_id in targets,
    )


def shown_notices(
    repo: ArtifactRepository, engagement: str | None, *, now: datetime | None = None,
) -> tuple[ChangeNotice, ...]:
    """The rejections of this engagement's work it is still shown."""
    shown = _is_shown_to(repo, now)
    return tuple(notice for notice in held_notices(repo, engagement) if shown(notice))


def listed_notices(
    repo: ArtifactRepository, engagement: str | None, *, with_take_back_left: bool,
) -> tuple[ListedNotice, ...]:
    """The notices shown; and where `with_take_back_left`, also each rejection no longer shown whose promotions
    can still be taken back. In the order decided."""
    shown = _is_shown_to(repo, None)
    listed = (ListedNotice(notice, shown(notice), _take_back_left(repo, notice)) for notice in held_notices(
        repo, engagement,
    ))
    return tuple(one for one in listed if one.shown or (with_take_back_left and one.take_back_left))


def shown_notice(repo: ArtifactRepository, engagement: str | None, notice_id: str) -> ChangeNotice:
    """The notice shown to the engagement under `notice_id`; `NoSuchNotice` where none is."""
    shown = next((one for one in shown_notices(repo, engagement) if one.notice_id == notice_id), None)
    if shown is None:
        raise NoSuchNotice(f"No notice '{notice_id}' is shown to this engagement.")
    return shown


def held_notice(repo: ArtifactRepository, engagement: str | None, notice_id: str) -> ChangeNotice:
    """The rejection under `notice_id`, shown, dismissed or expired; `NoSuchNotice` where no record holds it."""
    held = next((one for one in held_notices(repo, engagement) if one.notice_id == notice_id), None)
    if held is None:
        raise NoSuchNotice(f"No rejection '{notice_id}' of this engagement's work is held.")
    return held


def clear_notice(repo: ArtifactRepository, engagement: str | None, notice_id: str) -> ListedNotice:
    """Dismiss a notice for the engagement, answering it as it was; `NoSuchNotice` where none is shown.
    Dismissing is display: a promotion the notice names can still be taken back (`take_back_notice`)."""
    shown = shown_notice(repo, engagement, notice_id)
    _dismiss(repo, notice_id)
    return ListedNotice(shown, True, _take_back_left(repo, shown))


def take_back_notice(
    repo: ArtifactRepository, engagement: str | None, notice_id: str, *, dry_run: bool = True,
) -> TakeBackReport:
    """Take the rejected promotions of the rejection under `notice_id` back — its notice shown, dismissed or
    expired — and dismiss the notice where that leaves nothing on it: a notice whose every artifact is the
    engagement's again has nothing to tell. A notice that also names a rejected change, or a promotion that
    could not be taken back, stays. `NothingToTakeBack` where the notice names promotions and none is left."""
    notice = held_notice(repo, engagement, notice_id)
    if _names_a_promotion(notice) and not _take_back_left(repo, notice):
        raise NothingToTakeBack(notice_id)
    report = take_back_promotions(repo, notice, dry_run=dry_run)
    if report.executed and report.notice_dismissed:
        _dismiss(repo, notice_id)
    return report


def awaiting_take_back(
    repo: ArtifactRepository, engagement: str | None, *, now: datetime | None = None,
) -> dict[str, AwaitingTakeBack]:
    """Every reference a rejected promotion can still be taken back from, with the rejection that offers it:
    what that rejection's take-back would remove, whether its notice is still shown or not. A reference to
    work that can come back is not a broken one."""
    shown = _is_shown_to(repo, now)
    return {
        reference: AwaitingTakeBack.of(notice, shown=shown(notice))
        for notice in held_notices(repo, engagement)
        for reference in references_awaiting_take_back(repo, notice)
    }


def awaiting_take_back_in(
    engagement_root: Path, enterprise_root: Path, engagement: str | None = None,
) -> dict[str, AwaitingTakeBack]:
    """`awaiting_take_back` for the engagement checked out at `engagement_root`, named `engagement` where it
    is served under a name and by its directory otherwise: for a command given two directories."""
    repo = ArtifactRepository(combined_artifact_index(engagement_root, enterprise_root), scope=UNRESTRICTED)
    return awaiting_take_back(repo, engagement or engagement_id_from_repo_root(engagement_root))


def _names_a_promotion(notice: ChangeNotice) -> bool:
    return any(rejected_as == "promotion" for _change, rejected_as in notice.rejected)


def _take_back_left(repo: ArtifactRepository, notice: ChangeNotice) -> bool:
    """Whether any promotion `notice` names can still be taken back: the one rule the act and the list read."""
    return _names_a_promotion(notice) and bool(references_awaiting_take_back(repo, notice))


def _engagement_root(repo: ArtifactRepository) -> Path | None:
    return next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)


def _is_shown_to(repo: ArtifactRepository, now: datetime | None) -> Callable[[ChangeNotice], bool]:
    root = _engagement_root(repo)
    dismissed = _dismissed(root) if root is not None else frozenset()
    moment = now or datetime.now(UTC)
    return lambda notice: is_shown(notice, dismissed=dismissed, now=moment)


def _dismiss(repo: ArtifactRepository, notice_id: str) -> None:
    root = _engagement_root(repo)
    if root is None:
        raise NoSuchNotice(f"No notice '{notice_id}' is shown to this engagement.")
    path = root / RUNTIME_STATE_DIR / _DISMISSED
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(_dismissed(root) | {notice_id})), encoding="utf-8")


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
