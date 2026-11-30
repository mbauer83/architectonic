"""Checking a repository offered as an engagement: fetched where it is remote, looked at, and answered
with a digest that the add is then held to (`domain.repository.engagement_inspection`).

A remote repository is cloned into a staging folder of the engagements directory and removed again after
the check; the add clones it afresh into its own folder and attaches it only if it is still what was
checked. A folder is looked at where it is, and only inside the engagements directory.
"""

from __future__ import annotations

import secrets
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from src.application.repository_confinement import canonical, is_root, is_within
from src.domain.repository.engagement_inspection import (
    EngagementSource,
    FolderSource,
    GitSource,
    Inspection,
    SourceRefused,
    acceptable_name,
)

#: Where a remote repository is cloned for a check, inside the engagements directory.
STAGING = ".attaching"
#: The folder an engagement's repository is cloned into, inside its own: the workspace's standard layout.
REPOSITORY_FOLDER = "architecture-repository"


class RepositoryFetcher(Protocol):
    def clone(self, source: GitSource, into: Path) -> None: ...
    def discard(self, root: Path) -> None: ...


class RepositoryInspector(Protocol):
    def __call__(self, root: Path, *, name: str, source: str) -> Inspection: ...


@dataclass(frozen=True, slots=True)
class EngagementsDirectory:
    """The one folder engagements are attached from: a remote one is cloned into it, a local one must
    already be inside it."""

    root: Path

    def folder(self, source: FolderSource) -> Path:
        found = canonical(self.root / source.path)
        if not is_within(found, self.root) or is_root(found, self.root) or not found.is_dir():
            raise SourceRefused(f"There is no folder {source.path} inside the engagements directory.")
        return found

    def staging(self) -> Path:
        return self.root / STAGING / secrets.token_hex(8)

    def destination(self, name: str) -> Path:
        return self.root / name / REPOSITORY_FOLDER


def folder_to_look_at(directory: EngagementsDirectory, source: FolderSource, served_roots: Collection[Path]) -> Path:
    """The folder `source` names, refused where it is served already under another name."""
    root = directory.folder(source)
    if any(is_root(root, served) for served in served_roots):
        raise SourceRefused(f"The folder {source.path} is served already, under another name.")
    return root


def check_engagement(
    name: str, source: EngagementSource, *, directory: EngagementsDirectory, taken: Collection[str],
    served_roots: Collection[Path], fetcher: RepositoryFetcher, inspect: RepositoryInspector,
) -> Inspection:
    """What the repository is found to be, offered as `name`; nothing is attached and nothing is kept.
    Refused before anything is fetched for a name in use or a folder already served."""
    if acceptable_name(name) in taken:
        raise SourceRefused(f"An engagement called {name} is served already.", about="name")
    match source:
        case FolderSource():
            return inspect(folder_to_look_at(directory, source, served_roots), name=name, source=source.stated)
        case GitSource():
            staging = directory.staging()
            try:
                fetcher.clone(source, staging)
                return inspect(staging, name=name, source=source.stated)
            finally:
                fetcher.discard(staging)
