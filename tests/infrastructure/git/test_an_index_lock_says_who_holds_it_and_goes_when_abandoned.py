"""An index lock is named with who holds it and since when, and removed only where its holder is provably gone.

Git takes `index.lock` before it changes the index; a git process killed in between leaves it for good, and
every commit after that is refused. The one reader of the lock's standing (`index_lock`) says which process
of this machine holds it and since when, and counts it abandoned only when it is empty, nothing on the
machine holds it or works in the repository as git, every process could be asked, and it has lain long
enough for a holder the machine cannot see. Held against a process table the test builds, and against a
real process holding the file.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.infrastructure.git import index_lock as locks
from src.infrastructure.git.git_work_commits import commit_engagement_work
from src.infrastructure.git.index_lock import ABANDONED_AFTER, clear_abandoned, index_lock
from tests.support.git_workflow_fixtures import build_workflow_pair, git, write_entity

LONG_AGO = timedelta(hours=3)


def _repository(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    return repo


def _locked(repo: Path, *, content: str = "", lain: timedelta = timedelta(0)) -> Path:
    lock = repo / ".git" / "index.lock"
    lock.write_text(content, encoding="utf-8")
    since = (datetime.now(UTC) - lain).timestamp()
    os.utime(lock, (since, since))
    return lock


def _process(table: Path, pid: int, command: str, *, working_in: Path, open_files: tuple[Path, ...] = ()) -> Path:
    process = table / str(pid)
    (process / "fd").mkdir(parents=True)
    (process / "comm").write_text(f"{command}\n", encoding="utf-8")
    (process / "cwd").symlink_to(working_in)
    for number, held in enumerate(open_files):
        (process / "fd" / str(number)).symlink_to(held)
    return process


@pytest.fixture
def process_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A process table the test owns, holding one process that has nothing to do with any repository."""
    table = tmp_path / "proc"
    _process(table, 11, "sleep", working_in=tmp_path)
    monkeypatch.setattr(locks, "_PROC", table)
    return table


def test_a_repository_without_a_lock_has_none(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)

    assert index_lock(repo) is None and clear_abandoned(repo) is None


def test_a_lock_is_named_with_the_process_that_has_it_open(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, lain=LONG_AGO)
    _process(process_table, 4242, "git", working_in=tmp_path, open_files=(lock,))

    standing = index_lock(repo)

    assert standing is not None and [(one.pid, one.command) for one in standing.holders] == [(4242, "git")]
    assert "git (pid 4242)" in standing.told() and f"since {standing.since:%Y-%m-%d %H:%M}" in standing.told()
    assert clear_abandoned(repo) is None and lock.exists(), "a held lock is left exactly as it is"


def test_a_git_process_working_in_the_repository_counts_as_its_holder(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, lain=LONG_AGO)
    _process(process_table, 4243, "git", working_in=repo)
    _process(process_table, 4244, "git", working_in=tmp_path)

    standing = index_lock(repo)

    assert standing is not None and [one.pid for one in standing.holders] == [4243]
    assert clear_abandoned(repo) is None and lock.exists()


def test_an_empty_lock_nobody_holds_goes_once_it_has_lain_long_enough(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo)

    standing = index_lock(repo)

    assert standing is not None and standing.holders == () and standing.every_process_seen
    assert f"rm {lock}" in standing.told() and "no process on this machine holds it" in standing.told()
    assert clear_abandoned(repo) is None and lock.exists(), "a lock just taken may belong to a git not seen here"
    just_short = datetime.now(UTC) + ABANDONED_AFTER - timedelta(minutes=1)
    assert clear_abandoned(repo, now=just_short) is None and lock.exists()

    cleared = clear_abandoned(repo, now=datetime.now(UTC) + ABANDONED_AFTER)

    assert cleared is not None and cleared.path == lock and not lock.exists()


def test_a_lock_an_index_was_being_written_into_is_never_removed(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, content="DIRC", lain=LONG_AGO)

    standing = index_lock(repo)

    assert standing is not None and not standing.empty
    assert clear_abandoned(repo) is None and lock.exists()
    assert "an index was being written into it" in standing.told() and f"rm {lock}" in standing.told()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can ask every process, so none is beyond asking")
def test_a_git_process_that_cannot_be_asked_keeps_the_lock(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, lain=LONG_AGO)
    theirs = _process(process_table, 4245, "git", working_in=repo)
    (theirs / "fd").chmod(0o000)
    try:
        standing = index_lock(repo)
        cleared = clear_abandoned(repo)
    finally:
        (theirs / "fd").chmod(0o700)

    assert standing is not None and not standing.every_process_seen
    assert cleared is None and lock.exists()
    assert "not every process could be asked" in standing.told()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can ask every process, so none is beyond asking")
def test_another_users_process_that_is_not_git_does_not_keep_the_lock(tmp_path: Path, process_table: Path) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, lain=LONG_AGO)
    theirs = _process(process_table, 1, "init", working_in=tmp_path)
    (theirs / "fd").chmod(0o000)
    try:
        cleared = clear_abandoned(repo)
    finally:
        (theirs / "fd").chmod(0o700)

    assert cleared is not None and not lock.exists()


def test_a_machine_without_a_process_table_removes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repository(tmp_path)
    lock = _locked(repo, lain=LONG_AGO)
    monkeypatch.setattr(locks, "_PROC", tmp_path / "no-such-table")

    standing = index_lock(repo)

    assert standing is not None and not standing.every_process_seen
    assert clear_abandoned(repo) is None and lock.exists()


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="needs a process table to read")
def test_a_real_process_holding_the_file_is_found(tmp_path: Path) -> None:
    repo = _repository(tmp_path)
    lock = repo / ".git" / "index.lock"
    holder = subprocess.Popen(
        [sys.executable, "-c", "import sys, time; f = open(sys.argv[1], 'w'); print('held', flush=True); "
                               "time.sleep(120)", str(lock)],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "held"
        old = (datetime.now(UTC) - LONG_AGO).timestamp()
        os.utime(lock, (old, old))

        standing = index_lock(repo)

        assert standing is not None and holder.pid in [one.pid for one in standing.holders]
        assert f"pid {holder.pid}" in standing.told()
        assert clear_abandoned(repo) is None and lock.exists()
    finally:
        holder.kill()
        holder.wait()
        if holder.stdout is not None:
            holder.stdout.close()


# ── A save meets the lock ────────────────────────────────────────────────────────────────────────────

_SAVED = "REQ@1000000901.LckA.requirement-saved-past-a-lock"


def test_a_save_past_a_lock_that_may_be_held_is_refused_naming_it(tmp_path: Path, process_table: Path) -> None:
    engagement, _enterprise = build_workflow_pair(tmp_path)
    write_entity(engagement, _SAVED, "Requirement Saved Past A Lock")
    lock = _locked(engagement)
    head = git(engagement, "rev-parse", "HEAD")

    with pytest.raises(RuntimeError) as refused:
        commit_engagement_work(engagement, "save past a lock")

    assert "rm .git/index.lock" in str(refused.value), "named within the repository, for a caller not on the machine"
    assert str(engagement) not in str(refused.value)
    assert "since" in str(refused.value) and "Another git process" not in str(refused.value)
    assert git(engagement, "rev-parse", "HEAD") == head and lock.exists()


def test_a_save_removes_an_abandoned_lock_and_commits(tmp_path: Path, process_table: Path) -> None:
    engagement, _enterprise = build_workflow_pair(tmp_path)
    write_entity(engagement, _SAVED, "Requirement Saved Past A Lock")
    lock = _locked(engagement, lain=LONG_AGO)
    head = git(engagement, "rev-parse", "HEAD")

    commit = commit_engagement_work(engagement, "save past an abandoned lock")

    assert not lock.exists() and git(engagement, "rev-parse", "HEAD") == commit != head
