"""Reading what a repository held at another revision: a file's text, the paths under a directory, and the
commit that added a path.

Paths are given and answered relative to the directory asked in, which need not be the top of its git
repository: an engagement's repository may be a directory of a larger one.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.git._git_command import run_repo_git, run_repo_git_untrimmed


def text_at(directory: Path, revision: str, path: str) -> str | None:
    """The text `revision` holds at `path`, as it was written; None where it holds no file there."""
    rc, out, _ = run_repo_git_untrimmed(directory, "show", f"{revision}:./{path}")
    return out if rc == 0 else None


def paths_at(directory: Path, revision: str) -> tuple[str, ...]:
    """Every file `revision` holds under `directory`; none where the revision cannot be read."""
    rc, out, _ = run_repo_git(directory, "ls-tree", "-r", "-z", "--name-only", revision, "--", ".")
    return tuple(path for path in out.split("\0") if path) if rc == 0 else ()


def commit_that_added(directory: Path, path: str) -> str | None:
    """The latest commit in which `path` appeared, or None where no commit added it (or this is not git)."""
    rc, out, _ = run_repo_git(directory, "log", "--diff-filter=A", "--format=%H", "-1", "--", path)
    return out or None if rc == 0 else None


def parent_of(directory: Path, commit: str) -> str | None:
    """The commit `commit` was made on, or None for a first commit."""
    rc, out, _ = run_repo_git(directory, "rev-parse", "--verify", "--quiet", f"{commit}^")
    return out or None if rc == 0 else None
