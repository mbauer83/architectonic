"""What a commit on a working branch says about where its work comes from: the engagement that made it.

A working branch carries one engagement's promotions and submitted changes to the enterprise remote, where a
reviewer reads it on another deployment that knows nothing of the proposer's. The `Engagement` trailer on each
commit is what tells that reviewer whose work it is, and the accept commit names it again.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.git.commit_trailers import ENGAGEMENT_TRAILER, trailer
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import current_branch


def engagement_trailers(enterprise_root: Path) -> tuple[str, ...]:
    """The `Engagement` trailer of a commit about to be made in `enterprise_root`: the engagement this unit of
    work is about, where the checkout is on a working branch. None anywhere else: a commit on `main`, made by
    the deployment holding authority over the enterprise repository, is nobody's proposal."""
    branch = current_branch(enterprise_root)
    if branch is None or not branch.startswith(WORKING_BRANCH_PREFIX):
        return ()
    from src.infrastructure.rest.routers import _served  # noqa: PLC0415 — the process's served engagement

    served = _served.current()
    return (trailer(ENGAGEMENT_TRAILER, served.name),) if served is not None else ()
