"""Each commit the proposer's deployment makes on a working branch names its engagement. [B162 slice 4]

A reviewer on another deployment reads whose work a review is from the branch's commits, so the trailer is
written where the commit is made, and read back by the review through the same words.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.enterprise_review.reviews import read_reviews
from src.infrastructure.rest.routers import state
from tests.support.change_submission_fixtures import record_a_change, reviewer_clone, submit
from tests.support.git_workflow_fixtures import git


def test_a_submitted_branch_names_the_engagement_that_proposed_it(submission_workspace, tmp_path: Path) -> None:
    engagement, enterprise, repo = submission_workspace
    state.init_state(repo, engagement, enterprise, name="ENG-PAYMENTS")
    report = submit(engagement, enterprise, repo, record_a_change(engagement, repo, "Wording proposed"))

    message = git(enterprise, "log", "-1", "--format=%B", report.branch)
    (review,) = read_reviews(reviewer_clone(enterprise, tmp_path))

    assert "Engagement: ENG-PAYMENTS" in message
    assert review.origin.engagement == "ENG-PAYMENTS"


def test_a_commit_on_main_names_no_engagement(submission_workspace) -> None:
    from src.infrastructure.git.git_work_commits import commit_enterprise_work  # noqa: PLC0415
    from tests.support.git_workflow_fixtures import write_entity  # noqa: PLC0415

    engagement, enterprise, repo = submission_workspace
    state.init_state(repo, engagement, enterprise, name="ENG-PAYMENTS", admin_mode=True)
    write_entity(enterprise, "REQ@1000000709.Own.the-enterprise-own-requirement", "The Enterprise Own Requirement")

    commit_enterprise_work(enterprise, "The enterprise repository's own work")

    assert "Engagement:" not in git(enterprise, "log", "-1", "--format=%B")
