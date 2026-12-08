"""A rejection reaches the engagement that proposed the work, through the decision record. [B162 slice 5]

The reviewing deployment rejects and deletes the branch; the proposing deployment's reconciliation reads the
decision and closes the change as `rejected`, keeping the reason, who and when — rather than returning it to
`draft` as though the branch had simply gone.
"""

from __future__ import annotations

from pathlib import Path

from src.application.modeling.proposed_change import PROPOSAL_STATE, REJECTED_BY, REJECTION_REASON
from src.infrastructure.enterprise_review.review_accept import ChosenChange
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import read_reviews, review_id_of
from src.infrastructure.write.artifact_write.integration_cleanup import close_integrated_changes
from src.infrastructure.write.artifact_write.proposal_lifecycle import mark_proposal_state
from tests.support.change_submission_fixtures import record_a_change, reviewer_clone, submit
from tests.support.git_workflow_fixtures import git


def _reject_everything(reviewer: Path, reason: str) -> None:
    (review,) = read_reviews(reviewer)
    remainder = [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()]
    reject_changes(reviewer, review.review_id, remainder, reason=reason)


def test_a_rejected_change_closes_as_rejected_with_its_reason(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    change_id = record_a_change(engagement, repo, "Wording proposed")
    submit(engagement, enterprise, repo, change_id)
    repo.refresh()
    _reject_everything(reviewer_clone(enterprise, tmp_path), "Remodelled in another engagement.")
    git(enterprise, "fetch", "-q", "--prune", "origin")

    close_integrated_changes(repo)
    repo.refresh()

    record = repo.get_entity(change_id)
    assert record is not None
    assert record.extra[PROPOSAL_STATE] == "rejected"
    assert record.extra[REJECTION_REASON] == "Remodelled in another engagement."
    assert record.extra[REJECTED_BY] == "the local user"


def test_a_revision_submitted_after_the_decision_is_not_closed_by_it(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    change_id = record_a_change(engagement, repo, "Wording proposed")
    report = submit(engagement, enterprise, repo, change_id)
    repo.refresh()
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    assert review_id_of(report.branch) == review.review_id
    _reject_everything(reviewer, "Not like this.")
    _branch_moves_on(enterprise, report.branch)
    git(enterprise, "fetch", "-q", "--prune", "origin")

    close_integrated_changes(repo)
    repo.refresh()

    record = repo.get_entity(change_id)
    assert record is not None and record.extra[PROPOSAL_STATE] != "rejected"


def _branch_moves_on(enterprise: Path, branch: str) -> None:
    """The proposer's branch changes the rejected artifact again after the decision (a revision)."""
    from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, valid_entity_md  # noqa: PLC0415

    path = enterprise / "model" / "motivation" / "requirement" / f"{ENT_ENTITY_ID}.md"
    path.write_text(valid_entity_md(ENT_ENTITY_ID, "Revised After The Decision"), encoding="utf-8")
    git(enterprise, "checkout", "-q", branch)
    git(enterprise, "commit", "-qam", "a revision")


def test_a_rejected_change_is_terminal(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    change_id = record_a_change(engagement, repo, "Wording proposed")
    submit(engagement, enterprise, repo, change_id)
    repo.refresh()
    _reject_everything(reviewer_clone(enterprise, tmp_path), "No.")
    git(enterprise, "fetch", "-q", "--prune", "origin")
    close_integrated_changes(repo)
    repo.refresh()
    record = repo.get_entity(change_id)
    assert record is not None

    assert mark_proposal_state(record.path, artifact_id=change_id, state="rejected") is False


def test_a_rejected_change_stays_in_the_change_list_with_its_reason(submission_workspace, tmp_path: Path) -> None:
    from src.application.modeling.change_overview import change_row, recorded_changes  # noqa: PLC0415

    engagement, enterprise, repo = submission_workspace
    change_id = record_a_change(engagement, repo, "Wording proposed")
    submit(engagement, enterprise, repo, change_id)
    repo.refresh()
    _reject_everything(reviewer_clone(enterprise, tmp_path), "Remodelled in another engagement.")
    git(enterprise, "fetch", "-q", "--prune", "origin")
    close_integrated_changes(repo)
    repo.refresh()

    (row,) = [change_row(change) for change in recorded_changes(repo)]

    assert (row["artifact_id"], row["state"]) == (change_id, "rejected")
    assert row["rejection"] == {
        "reason": "Remodelled in another engagement.", "decided_by": "the local user",
        "decided_at": row["rejection"]["decided_at"],  # type: ignore[index]
    }
