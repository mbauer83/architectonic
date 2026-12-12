"""The index lock of a git repository: who holds it, since when, and whether its holder is gone.

Git takes `index.lock` before it changes the index and removes it when done. A git process that is killed
in between leaves the file behind, and every later commit to the repository is refused until somebody
removes it by hand. This module is the one reader of that file's standing:

* **who holds it** — the processes of this machine that have the file open, and the git processes working
  in the repository, read from the process table (`/proc`);
* **since when** — the file's modification time;
* **whether its holder is gone** — see `IndexLock.abandoned`. The lock is removed without being asked only
  then (`clear_abandoned`); in every other case the answer names the holder or the command that removes it.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.application.repository_confinement import is_within, repository_path
from src.infrastructure.git._git_command import run_repo_git

logger = logging.getLogger(__name__)

#: How long an empty lock nobody on this machine holds must have lain before it counts as abandoned. Git
#: holds an empty lock for the instant between taking it and writing the index into it; the wait is for a
#: holder this machine cannot see, such as a git run from the host into a mounted volume.
ABANDONED_AFTER = timedelta(minutes=10)

_PROC = Path("/proc")


@dataclass(frozen=True, slots=True)
class LockHolder:
    """A process of this machine that holds the lock, or is a git process working in the repository."""

    pid: int
    command: str


@dataclass(frozen=True, slots=True)
class IndexLock:
    """An index lock as it stands."""

    path: Path
    since: datetime
    empty: bool
    holders: tuple[LockHolder, ...]
    #: Whether every process of this machine could be asked. False where another user's processes run
    #: beside this one, or the machine has no process table to read: a holder may then be one not seen.
    every_process_seen: bool

    def abandoned(self, now: datetime) -> bool:
        """Whether the holder is provably gone: the lock is empty, so nothing was written into it; no
        process of this machine holds it or works in the repository, and every one of them could be asked;
        and it has lain longer than `ABANDONED_AFTER`."""
        return (
            self.empty and not self.holders and self.every_process_seen and now - self.since >= ABANDONED_AFTER
        )

    def told(self, *, within: Path | None = None) -> str:
        """Who holds the lock, since when, and how it goes. The file is named where it lies on this machine,
        or relative to the repository `within` for a caller who is not on it."""
        path = repository_path(self.path, (within,)) if within is not None else self.path
        since = self.since.strftime("%Y-%m-%d %H:%M:%SZ")
        if self.holders:
            named = ", ".join(f"{holder.command} (pid {holder.pid})" for holder in self.holders)
            return f"{path} is held by {named} since {since}; it goes when that process ends"
        seen = (
            "no process on this machine holds it" if self.every_process_seen
            else "no process this user can see holds it, and not every process could be asked"
        )
        state = "it is empty" if self.empty else "an index was being written into it"
        return (
            f"{path} exists since {since} and {seen}; {state}, so a git process stopped without removing "
            f"it. When no git is running in this repository from anywhere else, remove it: rm {path}"
        )


def index_lock(repo: Path) -> IndexLock | None:
    """The index lock of *repo* as it stands, or None where there is none."""
    rc, out, _ = run_repo_git(repo, "rev-parse", "--path-format=absolute", "--git-path", "index.lock")
    path = Path(out) if rc == 0 and out else None
    try:
        stat = path.stat() if path is not None else None
    except OSError:
        return None
    if path is None or stat is None:
        return None
    holders, every_process_seen = _holders(path, repo)
    return IndexLock(
        path=path, since=datetime.fromtimestamp(stat.st_mtime, UTC), empty=stat.st_size == 0,
        holders=holders, every_process_seen=every_process_seen,
    )


def clear_abandoned(repo: Path, *, now: datetime | None = None) -> IndexLock | None:
    """Remove the index lock of *repo* where its holder is provably gone, answering the lock removed.
    None where there is no lock, or one that may still be held: that one is left exactly as it is."""
    lock = index_lock(repo)
    if lock is None or not lock.abandoned(now or datetime.now(UTC)):
        return None
    try:
        lock.path.unlink()
    except OSError:
        return None
    logger.warning("Removed an abandoned index lock: %s (empty since %s, no holder)", lock.path, lock.since)
    return lock


def _holders(lock: Path, repo: Path) -> tuple[tuple[LockHolder, ...], bool]:
    """The processes that hold *lock* or are git working in *repo*, and whether every process was asked."""
    try:
        pids = sorted(int(entry.name) for entry in _PROC.iterdir() if entry.name.isdigit())
    except OSError:
        return (), False
    found: list[LockHolder] = []
    every_process_seen = bool(pids)
    for pid in pids:
        if pid == os.getpid():
            continue
        match _holds(_PROC / str(pid), lock, repo):
            case None:
                every_process_seen = False
            case str(command):
                found.append(LockHolder(pid, command))
            case _:
                pass
    return tuple(found), every_process_seen


def _holds(process: Path, lock: Path, repo: Path) -> str | bool | None:
    """The command of a process that holds the lock or is git working in the repository; False for one
    that does neither or ended meanwhile; None for one that cannot be asked.

    A process of another user answers its name and nothing else. Only git takes this lock, so one that is
    not git is taken not to hold it, and one that is git cannot be asked where it works."""
    try:
        command = (process / "comm").read_text(encoding="utf-8", errors="replace").strip()
    except FileNotFoundError:
        return False
    except OSError:
        return None
    is_git = command == "git" or command.startswith("git-")
    try:
        open_files = [_link(entry) for entry in (process / "fd").iterdir()]
        working_in = _link(process / "cwd")
    except FileNotFoundError:
        return False
    except OSError:
        return None if is_git else False
    if os.path.realpath(lock) in open_files:  # the table names a file where it is, past any link
        return command
    return command if is_git and working_in and is_within(Path(working_in), repo) else False


def _link(entry: Path) -> str:
    """Where a link of the process table points; empty for one that went meanwhile."""
    try:
        return os.readlink(entry)
    except FileNotFoundError:
        return ""
