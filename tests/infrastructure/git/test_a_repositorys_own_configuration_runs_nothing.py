"""No hook and no file-system monitor a repository names is run by a git process this product starts.
[4b.5a; C13, SC20]

A repository's `.git/config` and `.git/hooks` are content somebody else wrote. Git runs a configured
`core.fsmonitor` program for a mere `git status`, and a hook for a commit. The crafted repository here
names a program for each that leaves a file behind; with the product's git environment neither file
appears, and without it both do — so the test fails if git stops honouring what it relies on.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from src.application.git_process_environment import (
    INERT_CONFIGURATION,
    git_process_environment,
    with_configuration,
)


def _git(repository: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repository), *args], env=env, capture_output=True, text=True, timeout=60, check=False,
    )


def _plain() -> dict[str, str]:
    """A git environment as a shell would give it: this process's, without the product's configuration."""
    return {name: value for name, value in os.environ.items() if not name.startswith("GIT_CONFIG_")} | {
        "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.org",
        "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.org",
    }


@pytest.fixture
def crafted(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A repository whose configuration names a monitor and which keeps a hook; each leaves a mark."""
    repository, monitored, hooked = tmp_path / "crafted", tmp_path / "monitor-ran", tmp_path / "hook-ran"
    repository.mkdir()
    plain = _plain()
    _git(repository, "init", "-q", env=plain)
    (repository / "content.md").write_text("content\n", encoding="utf-8")
    monitor = tmp_path / "monitor.sh"
    monitor.write_text(f"#!/bin/sh\ntouch '{monitored}'\nexit 1\n", encoding="utf-8")
    monitor.chmod(0o755)
    _git(repository, "config", "core.fsmonitor", str(monitor), env=plain)
    hook = repository / ".git" / "hooks" / "pre-commit"
    hook.write_text(f"#!/bin/sh\ntouch '{hooked}'\n", encoding="utf-8")
    hook.chmod(0o755)
    return repository, monitored, hooked


def test_the_fixture_does_run_both_under_an_ordinary_git(crafted: tuple[Path, Path, Path]) -> None:
    repository, monitored, hooked = crafted
    plain = _plain()

    _git(repository, "status", env=plain)
    _git(repository, "add", "-A", env=plain)
    _git(repository, "commit", "-q", "-m", "x", env=plain)

    assert monitored.exists(), "git no longer runs core.fsmonitor for a status: the fixture proves nothing"
    assert hooked.exists(), "git no longer runs pre-commit: the fixture proves nothing"


@pytest.mark.verifies("REQ@1796315253.1C92wEY")
def test_neither_runs_under_the_products_git_environment(crafted: tuple[Path, Path, Path]) -> None:
    repository, monitored, hooked = crafted
    ours = git_process_environment(_plain())

    status = _git(repository, "status", "--porcelain", env=ours)
    _git(repository, "add", "-A", env=ours)
    committed = _git(repository, "commit", "-q", "-m", "x", env=ours)

    assert status.returncode == 0 and committed.returncode == 0, (status.stderr, committed.stderr)
    assert not monitored.exists() and not hooked.exists()


def test_the_configuration_outranks_the_repositorys_own(crafted: tuple[Path, Path, Path]) -> None:
    repository, _monitored, _hooked = crafted

    effective = _git(repository, "config", "--get", "core.fsmonitor", env=git_process_environment(_plain()))

    assert effective.stdout.strip() == "false"


def test_configuration_a_caller_already_gave_is_kept_and_this_is_counted_after_it() -> None:
    given = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.signingkey", "GIT_CONFIG_VALUE_0": "abc"}

    merged = with_configuration(given, INERT_CONFIGURATION)

    assert merged["GIT_CONFIG_COUNT"] == str(1 + len(INERT_CONFIGURATION))
    assert (merged["GIT_CONFIG_KEY_0"], merged["GIT_CONFIG_VALUE_0"]) == ("user.signingkey", "abc")
    assert (merged["GIT_CONFIG_KEY_1"], merged["GIT_CONFIG_VALUE_1"]) == INERT_CONFIGURATION[0]


def test_applying_it_twice_says_it_once() -> None:
    once = git_process_environment({"PATH": "/usr/bin", "GIT_CONFIG_COUNT": "0"})
    twice = git_process_environment(once)

    assert twice == once
    assert twice["GIT_CONFIG_COUNT"] == str(len(INERT_CONFIGURATION))
