from __future__ import annotations

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from src.application.git_process_environment import git_process_environment


def run_git(
    repo: Path,
    args: Sequence[str],
    *,
    timeout: float | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a synchronous git mutation or probe through the mediated adapter."""
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        env=git_process_environment(env),
    )
