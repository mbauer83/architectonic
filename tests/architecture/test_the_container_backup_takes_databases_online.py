"""`docker/backup-volumes.sh` takes each database with the product's own online backup, and nothing else.

The identity store, the decision log and the assurance store keep their newest commits in a write-ahead
log, so a copy of their files taken while the backend writes can miss them or tear. The script runs
against a deployment that serves, so it asks `arch-identity backup` and `arch-assurance backup` for those
and archives only the file volumes — with the app paused, and resumed whatever happens.

Driven here against a stand-in for `docker compose` that records what it was asked and answers as a
deployment would, because the script is the deployment's and a test of the commands beneath it would
pass while the script still archived a live database. `tools/deployment/exercise_backup_restore.sh`
runs it against a real container.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.source_paths import REPO_ROOT

_SCRIPT = REPO_ROOT / "docker" / "backup-volumes.sh"

#: Records each call as one JSON line and answers it. RUNNING lists the services running; ACCOUNTS and
#: ASSURANCE say whether the deployment has them; FAIL_TAR_ON names a mount whose archive fails;
#: JOURNAL_PRESENT says whether the revocation journal volume holds anything.
_FAKE_COMPOSE = r'''
import io, json, os, sys, tarfile
args = sys.argv[1:]
with open(os.environ["CALLS"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\n")
running = os.environ.get("RUNNING", "").split()

def tar_of(name, gz):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz" if gz else "w") as archive:
        data = b"content"
        info = tarfile.TarInfo(name); info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    sys.stdout.buffer.write(buffer.getvalue())

command = args[0]
if command == "ps":
    print("c0ffee" if args[-1] in running else "")
    sys.exit(0)
if command in ("pause", "unpause"):
    sys.exit(0)
if command == "exec":
    argv = args[3:]
else:
    at = args.index("--entrypoint")
    entrypoint, after = args[at + 1], args[at + 3:]
    argv = after if entrypoint == "with-live-settings" else [entrypoint, *after]
program = argv[0]
if program == "tar":
    if argv[argv.index("-C") + 1] == os.environ.get("FAIL_TAR_ON"):
        sys.exit(2)
    tar_of("file", gz=True)
elif program == "python":
    code = argv[2]
    if "importlib.metadata" in code:
        print("0.13.0")
    elif "auth_settings().required" in code:
        sys.exit(0 if os.environ.get("ACCOUNTS") == "1" else 3)
    elif "resolve_manifest" in code:
        print("/app/.arch-assurance/store.db")
        sys.exit(0 if os.environ.get("ASSURANCE") == "1" else 3)
elif program == "sh":
    script = argv[2]
    if "arch-identity backup" in script:
        tar_of("identity.sqlite3", gz=False)
    elif "arch-assurance backup" in script:
        sys.stdout.write("encrypted store")
    elif "ls -A" in script:
        print("entries" if os.environ.get("JOURNAL_PRESENT") == "1" else "")
    else:
        sys.stdin.buffer.read()
'''


def _deployment(tmp_path: Path, **answers: str) -> tuple[dict[str, str], Path]:
    tmp_path.mkdir(exist_ok=True)
    fake = tmp_path / "fake_compose.py"
    fake.write_text(_FAKE_COMPOSE, encoding="utf-8")
    calls = tmp_path / "calls.jsonl"
    env = {
        **os.environ, "COMPOSE": f"{sys.executable} {fake}", "CALLS": str(calls), "RUNNING": "app",
        **answers,
    }
    return env, calls


def _run(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["sh", str(_SCRIPT), *args], env=env, capture_output=True, text=True, timeout=120)


def _calls(path: Path) -> list[list[str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _archived_mounts(calls: list[list[str]]) -> list[str]:
    return [call[call.index("-C") + 1] for call in calls if "--entrypoint" in call and "tar" in call and "-C" in call]


def _position(calls: list[list[str]], predicate) -> int:  # type: ignore[no-untyped-def]
    return next(index for index, call in enumerate(calls) if predicate(call))


def test_the_databases_are_copied_by_their_owners_and_never_archived_as_files(tmp_path: Path) -> None:
    env, calls_file = _deployment(tmp_path, ACCOUNTS="1", ASSURANCE="1")

    done = _run(env, "backup", str(tmp_path / "backup"))

    assert done.returncode == 0, done.stderr
    calls = _calls(calls_file)
    commands = [" ".join(call) for call in calls]
    assert any("arch-identity backup" in command for command in commands)
    assert any("arch-assurance backup" in command for command in commands)
    assert not {"/app/.arch-identity", "/app/.arch-assurance"} & set(_archived_mounts(calls))
    assert (tmp_path / "backup" / "identity" / "identity.sqlite3").is_file()
    assert (tmp_path / "backup" / "assurance-store.db").read_text(encoding="utf-8") == "encrypted store"


def test_the_files_are_archived_while_the_app_is_paused(tmp_path: Path) -> None:
    env, calls_file = _deployment(tmp_path)

    assert _run(env, "backup", str(tmp_path / "backup")).returncode == 0

    calls = _calls(calls_file)
    paused = _position(calls, lambda call: call[:2] == ["pause", "app"])
    resumed = _position(calls, lambda call: call[:2] == ["unpause", "app"])
    archives = [index for index, call in enumerate(calls) if "tar" in call and "-czf" in call]
    assert archives and paused < min(archives) and max(archives) < resumed


def test_a_failed_archive_still_resumes_the_app(tmp_path: Path) -> None:
    env, calls_file = _deployment(tmp_path, FAIL_TAR_ON="/data")

    done = _run(env, "backup", str(tmp_path / "backup"))

    assert done.returncode != 0
    assert ["unpause", "app"] in [call[:2] for call in _calls(calls_file)]


def test_without_accounts_or_assurance_there_is_nothing_of_theirs_to_copy(tmp_path: Path) -> None:
    env, _calls_file = _deployment(tmp_path)

    assert _run(env, "backup", str(tmp_path / "backup")).returncode == 0

    assert not (tmp_path / "backup" / "identity").exists()
    assert not (tmp_path / "backup" / "assurance-store.db").exists()


@pytest.fixture
def backup(tmp_path: Path) -> Path:
    env, _calls_file = _deployment(tmp_path, ACCOUNTS="1", ASSURANCE="1")
    assert _run(env, "backup", str(tmp_path / "backup")).returncode == 0
    return tmp_path / "backup"


def test_a_restore_keeps_a_journal_that_survived_and_then_replays_it(tmp_path: Path, backup: Path) -> None:
    env, calls_file = _deployment(tmp_path / "b", RUNNING="", JOURNAL_PRESENT="1")

    done = _run(env, "restore", str(backup))

    assert done.returncode == 0, done.stderr
    calls = _calls(calls_file)
    replaced = [call[-1] for call in calls if "find \"$1\" -mindepth 1 -delete && tar -xzf - -C \"$1\"" in call]
    assert "/app/.arch-identity-journal" not in replaced
    assert "/data" in replaced
    restored = _position(calls, lambda call: call[-2:] == ["arch-identity", "restore"])
    assert all(_position(calls, lambda call, m=mount: call[-1] == m) < restored for mount in replaced)


def test_a_restore_refuses_while_the_app_runs(tmp_path: Path, backup: Path) -> None:
    env, _calls_file = _deployment(tmp_path / "b")

    assert _run(env, "restore", str(backup)).returncode != 0
