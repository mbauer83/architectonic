"""Deleting a review's branch once everything on it is decided, from the deployment that decided it.

A branch whose every change is accepted, rejected or already on `main` has nothing left for anyone to do, so the
reviewing deployment deletes it at the decision that leaves nothing open — the review leaves the list at once,
without waiting for the proposing deployment to be up. The proposer's reconciliation reads the decision record,
so a deleted branch is not mistaken there for one that went away undecided.

The deletion is leased on the tip that was decided: a proposer who pushed more in the meantime keeps the branch,
and the new changes stay open.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review
from src.infrastructure.git._git_command import push_to_origin
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import commit_of


def close_if_decided(enterprise_root: Path, review_id: str) -> bool:
    """Delete the review's branch where nothing on it is left open; whether it is now closed."""
    branch = f"{WORKING_BRANCH_PREFIX}{review_id}"
    tip = commit_of(enterprise_root, f"origin/{branch}")
    if tip is None:
        return True
    try:
        if read_review(enterprise_root, review_id).has_open():
            return False
    except NoSuchReview:
        pass
    rc, _, _ = push_to_origin(
        enterprise_root, f"--force-with-lease=refs/heads/{branch}:{tip}", "origin", f":refs/heads/{branch}",
    )
    if rc == 0:
        from src.infrastructure.git._git_command import run_repo_git  # noqa: PLC0415

        run_repo_git(enterprise_root, "update-ref", "-d", f"refs/remotes/origin/{branch}")
    return rc == 0
