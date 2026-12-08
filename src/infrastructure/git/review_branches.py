"""The review branches the enterprise remote holds open, as this checkout last heard of them.

A submission or a promotion publishes a working branch (`WORKING_BRANCH_PREFIX`); a review is open while
that branch carries content `origin/main` does not have. Read from the remote-tracking refs the background
sync keeps fetched, never from the network: a read of the review must not wait on the remote, and the
sync's fetch is where a failing remote is deferred and reported.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.infrastructure.git._git_command import run_repo_git
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import content_changed_against_upstream


@dataclass(frozen=True, slots=True)
class ReviewBranch:
    """One open review branch: its name on the remote, the commit it is at, and the content paths it changes."""

    name: str
    tip: str
    changed_paths: tuple[str, ...]

    @property
    def ref(self) -> str:
        return f"origin/{self.name}"


def open_review_branches(enterprise_root: Path) -> tuple[ReviewBranch, ...]:
    """Every working branch on the remote that changes content upstream does not hold, by name."""
    rc, out, _ = run_repo_git(
        enterprise_root, "for-each-ref", "--format=%(refname:lstrip=3) %(objectname)",
        f"refs/remotes/origin/{WORKING_BRANCH_PREFIX}*",
    )
    if rc != 0:
        return ()
    listed = (line.split(" ", 1) for line in out.splitlines() if " " in line)
    branches = (
        ReviewBranch(name, tip, content_changed_against_upstream(enterprise_root, f"origin/{name}") or ())
        for name, tip in listed
    )
    return tuple(sorted((branch for branch in branches if branch.changed_paths), key=lambda branch: branch.name))
