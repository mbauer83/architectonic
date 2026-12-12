"""Recording a repository's own work: staging it, committing it under the server's identity, pushing it.

Both tiers are here on purpose. The engagement and enterprise commits differ only in which paths they
stage and which message they carry, and splitting them by tier would put one copy of the
stage-commit-report sequence on each side of the boundary — which is what the exclude-pathspec below
exists to prevent going wrong twice.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path

from src.application.write_journal import carried_by, still_pending
from src.infrastructure.git._git_command import (
    STAGE_ALL_BUT_RUNTIME_STATE,
    commit_with_identity,
    push_to_origin,
    run_repo_git,
)
from src.infrastructure.git.commit_trailers import work_trailers
from src.infrastructure.git.git_repository_state import (
    commits_ahead_of_upstream,
    current_commit,
    has_uncommitted_changes,
    staged_content_paths,
    uncommitted_content_paths,
)
from src.infrastructure.git.index_lock import clear_abandoned, index_lock
from src.infrastructure.git.working_branch_trailers import engagement_trailers
from src.infrastructure.write.write_journal_file import keep_only, read_journal

logger = logging.getLogger(__name__)


def _commit_what_is_staged(repo: Path, message: str, stated: Sequence[str] = ()) -> tuple[int, str, str]:
    """Commit what is staged, saying whose writes it carries; then forget the writes it carried.

    The records are those of the write journal whose files this commit holds (`carried_by`): a change
    discarded or withdrawn since it was written is in no commit and is not named. Once the commit is
    made, a record is kept only while its change is still in the tree uncommitted (`still_pending`).
    A commit that fails changes nothing, the journal included.
    """
    records = read_journal(repo)
    committed = staged_content_paths(repo) if records else frozenset()
    rc, out, stderr = commit_with_identity(repo, message, [*stated, *work_trailers(carried_by(records, committed))])
    if rc == 0 and records:
        keep_only(repo, still_pending(records, committed, uncommitted_content_paths(repo)))
    return rc, out, stderr


def _stage(repo: Path, whose: str) -> None:
    """Stage the repository's work for a save. An index lock whose holder is provably gone is removed first;
    one that may be held refuses the save, naming its holder, before git is asked to stage past it."""
    clear_abandoned(repo)
    if (lock := index_lock(repo)) is not None:
        raise RuntimeError(f"Failed to stage {whose} changes: {lock.told(within=repo)}")
    rc, _, stderr = run_repo_git(repo, *STAGE_ALL_BUT_RUNTIME_STATE)
    if rc != 0:
        raise RuntimeError(f"Failed to stage {whose} changes: {stderr}")


def commit_enterprise_work(
    enterprise_root: Path,
    message: str,
) -> str:
    """Stage and commit all changes in the enterprise repo. Returns the new commit hash.

    Verifies the whole working tree first (it may hold manually edited files);
    a failing tree rejects the save with no commit and no state change. On a working branch the commit names
    the engagement whose work it carries (`engagement_trailers`), which is what a review says it is proposed by.
    """
    from src.infrastructure.write.save_commit_verification import assert_repository_verifies  # noqa: PLC0415

    if not has_uncommitted_changes(enterprise_root):
        raise ValueError("No changes to save in the enterprise repository")
    assert_repository_verifies(enterprise_root)
    _stage(enterprise_root, "enterprise")
    rc, _, stderr = _commit_what_is_staged(enterprise_root, message, engagement_trailers(enterprise_root))
    if rc != 0:
        raise RuntimeError(f"Failed to commit enterprise changes: {stderr}")
    commit = current_commit(enterprise_root) or ""
    logger.info("Enterprise work saved: %.7s — %s", commit, message)
    return commit




def commit_engagement_work(
    engagement_root: Path,
    message: str,
) -> str:
    """Stage and commit all changes in the engagement repo. Returns the commit hash.

    Verifies the whole working tree first (it may hold manually edited files);
    a failing tree rejects the save with no commit and no state change.
    """
    from src.infrastructure.write.save_commit_verification import assert_repository_verifies  # noqa: PLC0415

    if not has_uncommitted_changes(engagement_root):
        raise ValueError("No changes to save in the engagement repository")
    assert_repository_verifies(engagement_root)
    _stage(engagement_root, "engagement")
    rc, _, stderr = _commit_what_is_staged(engagement_root, message)
    if rc != 0:
        raise RuntimeError(f"Failed to commit engagement changes: {stderr}")
    commit = current_commit(engagement_root) or ""
    logger.info("Engagement work saved: %.7s — %s", commit, message)
    return commit


class FormatUpgradeLeftUncommitted(RuntimeError):
    """The upgrade's output is written and git refused to record it; the message is git's own."""


def _left_by_an_upgrade(repo: Path) -> Path:
    """Where a repository remembers a format upgrade it could not commit: inside `.git`, never in the tree."""
    _, out, _ = run_repo_git(repo, "rev-parse", "--path-format=absolute", "--git-path", "arch-format-upgrade-left")
    return Path(out)


def _as_it_stands(repo: Path) -> str:
    return json.dumps({"head": current_commit(repo), "paths": sorted(uncommitted_content_paths(repo))})


def _remember_what_was_left(repo: Path) -> None:
    _left_by_an_upgrade(repo).write_text(_as_it_stands(repo), encoding="utf-8")


def holds_only_an_uncommitted_format_upgrade(repo: Path) -> bool:
    """Whether the tree is exactly as a format upgrade left it when its commit failed.

    That is what lets a repeat of the upgrade make the commit the first run could not: same commit
    underneath, same paths changed. Anything else — a commit since, a path more or fewer — and the tree
    holds somebody's own changes, which a format commit must not carry.
    """
    record = _left_by_an_upgrade(repo)
    return record.is_file() and record.read_text(encoding="utf-8") == _as_it_stands(repo)


def commit_format_upgrade(repo_root: Path, message: str, *, trailers: Sequence[str] = ()) -> str:
    """Commit what a persisted-format upgrade wrote, as one recognisable commit. Returns its hash.

    The caller has established that the tree was clean before the upgrade wrote, so everything staged
    is the upgrade's own output — which is why, unlike `commit_engagement_work`, this does not verify the
    whole tree first: the upgrade's steps already did, and a fixture-sized repository need not be a valid
    architecture repository to have its format recorded.
    """
    rc, _, stderr = run_repo_git(repo_root, *STAGE_ALL_BUT_RUNTIME_STATE)
    if rc == 0:
        rc, _, stderr = commit_with_identity(repo_root, message, trailers)
    if rc != 0:
        _remember_what_was_left(repo_root)
        raise FormatUpgradeLeftUncommitted(stderr)
    _left_by_an_upgrade(repo_root).unlink(missing_ok=True)
    commit = current_commit(repo_root) or ""
    logger.info("Format upgrade committed: %.7s — %s", commit, message)
    return commit


def push_engagement(engagement_root: Path) -> None:
    """Push the engagement repo's current branch to origin."""
    rc, _, stderr = push_to_origin(engagement_root)
    if rc != 0:
        raise RuntimeError(f"Failed to push engagement changes: {stderr}")
    logger.info("Engagement changes pushed to remote")


def save_engagement_work(
    engagement_root: Path,
    message: str,
    *,
    push: bool,
) -> str:
    """Commit the engagement repository's changes and, when asked, push them. Returns the commit.

    Repeating a save whose push failed converges: with nothing left to commit and commits the
    upstream does not have, it pushes them. That is the retry after a refused credential has been
    supplied, and refusing it as "no changes to save" would leave the committed work unpublished
    with no way to publish it from where it was saved. The REST route and the MCP tool both save
    through here, so the two cannot disagree about it.
    """
    if push and not has_uncommitted_changes(engagement_root) and commits_ahead_of_upstream(engagement_root):
        push_engagement(engagement_root)
        return current_commit(engagement_root) or ""
    commit = commit_engagement_work(engagement_root, message)
    if push:
        push_engagement(engagement_root)
    return commit
