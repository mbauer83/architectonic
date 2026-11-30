"""Fetching a repository offered as an engagement, hardened against what it may carry.

The clone runs with the inert configuration every git process of this product has (`core.fsmonitor`
off, hooks nowhere), stated again on its command line, and with git's file transports refused: a
repository cannot have a submodule or a redirect read the host's own files. Submodules are not cloned.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from src.domain.repository.engagement_inspection import GitSource
from src.infrastructure.artifact_index.bootstrap import close_shared_indexes_under
from src.infrastructure.workspace.git_remote import run_git

#: Configuration the clone runs under, whatever the repository, the user or the system says.
HARDENED_CLONE: tuple[str, ...] = (
    "-c", "core.fsmonitor=false",
    "-c", "core.hooksPath=/dev/null",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
)


def without_locations(message: str, *roots: Path) -> str:
    """`message` with every location of `roots` replaced by what it is: where the deployment keeps a
    repository is said to nobody."""
    for root in roots:
        for spelled in {str(root), str(root.resolve())}:
            message = message.replace(spelled, "the engagement's folder")
    return message


class FetchFailed(RuntimeError):
    """The repository could not be fetched; the message is git's own, for the administrator."""


class HardenedGitFetcher:
    """Clones with the deployment's machine account; never into a folder that exists."""

    def clone(self, source: GitSource, into: Path) -> None:
        if into.exists():
            raise FetchFailed("The engagement's folder exists already; nothing is cloned over it.")
        into.parent.mkdir(parents=True, exist_ok=True)
        try:
            result = run_git([
                *HARDENED_CLONE, "clone", "--no-recurse-submodules", "--branch", source.branch, "--",
                source.url, str(into),
            ], env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        except subprocess.TimeoutExpired as late:
            self.discard(into)
            raise FetchFailed("The repository could not be fetched in time.") from late
        if result.returncode != 0:
            self.discard(into)
            said = result.stderr.strip() or f"git clone exited {result.returncode}"
            raise FetchFailed(without_locations(said, into))

    def discard(self, root: Path) -> None:
        """Remove a fetched repository that is not attached, and whatever was opened on it."""
        close_shared_indexes_under(root)
        shutil.rmtree(root, ignore_errors=True)
