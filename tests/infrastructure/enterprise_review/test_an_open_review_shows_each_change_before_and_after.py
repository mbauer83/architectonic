"""What a reviewer of the enterprise repository is shown of an open review. [B162]

On the deployment that holds authority over the enterprise repository, a review is a working branch on the
enterprise remote that carries content `origin/main` does not. A reviewer is shown each artifact it adds,
changes or removes, by name, with what upstream says beside what the branch would make it say — the
comparison its proposer saw. A branch whose content upstream already holds is no longer open.

Real repositories with a local bare remote: the proposer submits from its own enterprise checkout, and
the reviewer reads a second clone of the same remote, as two deployments do.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.enterprise_review.reviews import read_reviews as open_reviews
from tests.support.change_submission_fixtures import (
    main_moves_on,
    record_a_change,
    reviewer_clone,
    submit,
)
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git

_WORDING = "Wording the engagement proposes"


def test_a_submitted_change_is_open_for_review_with_both_sides(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    submit(engagement, enterprise, repo, record_a_change(engagement, repo, _WORDING))

    reviews = open_reviews(reviewer_clone(enterprise, tmp_path))

    assert len(reviews) == 1
    (change,) = reviews[0].units
    assert (change.key.artifact_id, change.key.kind, change.status) == (ENT_ENTITY_ID, "entity", "changed")
    summary = {field.field: field for field in change.fields}["summary"]
    assert summary.after == _WORDING and summary.before != _WORDING


def test_nothing_is_open_where_nothing_was_submitted(submission_workspace, tmp_path: Path) -> None:
    _engagement, enterprise, _repo = submission_workspace

    assert open_reviews(reviewer_clone(enterprise, tmp_path)) == ()


def test_a_branch_upstream_already_holds_is_not_open(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    report = submit(engagement, enterprise, repo, record_a_change(engagement, repo, _WORDING))
    reviewer = reviewer_clone(enterprise, tmp_path)
    git(reviewer, "merge", "-q", f"origin/{report.branch}")
    git(reviewer, "push", "-q", "origin", "main")
    git(reviewer, "fetch", "-q", "origin")

    assert open_reviews(reviewer) == ()


def test_what_main_gained_after_the_fork_is_not_shown_as_removed(submission_workspace, tmp_path: Path) -> None:
    """The review is what the branch changed since it forked, not every difference from `main` now."""
    engagement, enterprise, repo = submission_workspace
    submit(engagement, enterprise, repo, record_a_change(engagement, repo, _WORDING))
    reviewer = reviewer_clone(enterprise, tmp_path)
    main_moves_on(reviewer)

    (review,) = open_reviews(reviewer)

    assert [(change.key.artifact_id, change.status) for change in review.units] == [(ENT_ENTITY_ID, "changed")]


def test_a_branch_merged_on_the_host_after_main_moved_is_not_open(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    report = submit(engagement, enterprise, repo, record_a_change(engagement, repo, _WORDING))
    reviewer = reviewer_clone(enterprise, tmp_path)
    main_moves_on(reviewer)
    git(reviewer, "merge", "-q", "--no-ff", "-m", "accepted", f"origin/{report.branch}")
    git(reviewer, "push", "-q", "origin", "main")
    git(reviewer, "fetch", "-q", "origin")

    assert open_reviews(reviewer) == ()
