"""What a review branch carries is read from where it forked, and held against `main` as it is now. [B162]

Two questions share one comparison: which content paths a branch carries that upstream lacks (what a
reviewer is shown, and what replacing the branch would leave behind) and whether upstream holds all of it
(when a branch merged on the host may be retired). Both must survive `main` moving after the fork — the
ordinary case once a reviewer accepts one set while another waits — and a merge on the host that leaves
no hash to compare.

Real repositories with a local bare remote: the proposer submits from its enterprise checkout, and a
reviewer's clone of the same remote moves `main` and merges, as the git host does.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.git.git_repository_state import content_changed_against_upstream, content_is_upstream
from tests.support.change_submission_fixtures import main_moves_on, record_a_change, reviewer_clone, submit
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git

_CHANGED_PATH = f"model/motivation/requirement/{ENT_ENTITY_ID}.md"


def _submitted_then_main_moved(workspace: tuple, tmp_path: Path) -> tuple[Path, Path, str]:
    engagement, enterprise, repo = workspace
    report = submit(engagement, enterprise, repo, record_a_change(engagement, repo, "Proposed wording"))
    reviewer = reviewer_clone(enterprise, tmp_path)
    main_moves_on(reviewer)
    return enterprise, reviewer, report.branch


def _host_accepts(reviewer: Path, branch: str, *how: str) -> None:
    git(reviewer, "merge", "-q", *how, f"origin/{branch}")
    if "--squash" in how:
        git(reviewer, "commit", "-q", "-m", "accepted, squashed")
    git(reviewer, "push", "-q", "origin", "main")


class TestMainMovedAfterTheFork:
    def test_the_branch_carries_only_what_it_changed(self, submission_workspace, tmp_path: Path) -> None:
        enterprise, _reviewer, branch = _submitted_then_main_moved(submission_workspace, tmp_path)
        git(enterprise, "fetch", "-q", "origin")

        assert content_changed_against_upstream(enterprise, branch) == (_CHANGED_PATH,)

    def test_an_unmerged_branch_is_not_upstream(self, submission_workspace, tmp_path: Path) -> None:
        """The destructive direction: a branch read as merged is deleted from the remote."""
        enterprise, _reviewer, branch = _submitted_then_main_moved(submission_workspace, tmp_path)
        git(enterprise, "fetch", "-q", "origin")

        assert not content_is_upstream(enterprise, branch)


class TestMergedOnTheHostAfterMainMoved:
    def test_a_merge_commit_reads_as_merged(self, submission_workspace, tmp_path: Path) -> None:
        enterprise, reviewer, branch = _submitted_then_main_moved(submission_workspace, tmp_path)
        _host_accepts(reviewer, branch, "--no-ff", "-m", "accepted")
        git(enterprise, "fetch", "-q", "origin")

        assert content_is_upstream(enterprise, branch)
        assert content_changed_against_upstream(enterprise, branch) == ()

    def test_a_squash_reads_as_merged(self, submission_workspace, tmp_path: Path) -> None:
        """No hash of the branch survives a squash, so only the content can say it arrived."""
        enterprise, reviewer, branch = _submitted_then_main_moved(submission_workspace, tmp_path)
        _host_accepts(reviewer, branch, "--squash")
        git(enterprise, "fetch", "-q", "origin")

        assert content_is_upstream(enterprise, branch)
