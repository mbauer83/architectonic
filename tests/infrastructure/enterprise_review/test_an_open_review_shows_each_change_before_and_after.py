"""What a reviewer of the enterprise repository is shown of an open review. [B162]

On the deployment that holds authority over the enterprise repository, a review is a working branch on the
enterprise remote that carries content `origin/main` does not. A reviewer is shown each artifact it adds,
changes or removes, by name, with what upstream says beside what the branch would make it say — the
comparison its proposer saw. A branch whose content upstream already holds is no longer open.

Real repositories with a local bare remote: the proposer submits from its own enterprise checkout, and
the reviewer reads a second clone of the same remote, as two deployments do.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.infrastructure.enterprise_review.open_reviews import open_reviews
from tests.infrastructure.write.test_submitting_a_change_puts_it_in_front_of_a_reviewer import (
    _record_a_change,
    _submit,
    workspace,  # noqa: F401 — the fixture, by name
)
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git

_WORDING = "Wording the engagement proposes"


def _reviewer_clone(enterprise: Path, tmp_path: Path) -> Path:
    remote = git(enterprise, "remote", "get-url", "origin").strip()
    reviewer = tmp_path / "reviewer"
    subprocess.run(["git", "clone", "-q", remote, str(reviewer)], check=True, capture_output=True)
    return reviewer


def test_a_submitted_change_is_open_for_review_with_both_sides(workspace, tmp_path: Path) -> None:  # noqa: F811
    engagement, enterprise, repo = workspace
    _submit(engagement, enterprise, repo, _record_a_change(engagement, repo, _WORDING))

    reviews = open_reviews(_reviewer_clone(enterprise, tmp_path))

    assert len(reviews) == 1
    (change,) = reviews[0].changes
    assert (change.artifact_id, change.kind, change.status) == (ENT_ENTITY_ID, "entity", "changed")
    summary = {field.field: field for field in change.fields}["summary"]
    assert summary.after == _WORDING and summary.before != _WORDING


def test_nothing_is_open_where_nothing_was_submitted(workspace, tmp_path: Path) -> None:  # noqa: F811
    _engagement, enterprise, _repo = workspace

    assert open_reviews(_reviewer_clone(enterprise, tmp_path)) == ()


def test_a_branch_upstream_already_holds_is_not_open(workspace, tmp_path: Path) -> None:  # noqa: F811
    engagement, enterprise, repo = workspace
    report = _submit(engagement, enterprise, repo, _record_a_change(engagement, repo, _WORDING))
    reviewer = _reviewer_clone(enterprise, tmp_path)
    git(reviewer, "merge", "-q", f"origin/{report.branch}")
    git(reviewer, "push", "-q", "origin", "main")
    git(reviewer, "fetch", "-q", "origin")

    assert open_reviews(reviewer) == ()
