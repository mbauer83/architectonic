"""What a repository offered as an engagement is found to be, before it is attached.

A repository attached to a deployment is content somebody else wrote, and the deployment serves it to
everyone with a role on it. So it is looked at first, and what is found decides the outcome:

- its **format** against the format contract this product writes: `current`; `upgradable` (the
  `arch-repair upgrade` steps it still needs are named, and it is attached read-only until they are
  applied); `too_new` (written by a newer product); `invalid` (not an architecture repository);
- **findings** about what it carries. A symbolic link that resolves outside the repository, or a
  repository beyond the size limits, is refused. Access files (`.arch-repo/access/`) and git
  configuration that would run a program are reported and attached inert: repositories carry no
  grants (the access store holds them), and no git process of this product runs a repository's
  monitor or hooks.

The answer carries a digest of what was looked at — the name, the source, every file's content, and the
outcome — and the add is held to it: what is attached is what was checked.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal

FormatStanding = Literal["current", "upgradable", "too_new", "invalid"]
FindingKind = Literal["symlink_outside", "too_large", "access_files", "git_configuration_inert"]
Outcome = Literal["current", "upgradable", "findings", "refused"]

#: The most a repository may hold, its history included. Architecture repositories are text: these are
#: far above any seen, and low enough that a repository offered by mistake (or to fill the disk) is
#: refused rather than served.
MAX_TOTAL_BYTES = 2 * 1024**3
MAX_FILES = 250_000
MAX_FILE_BYTES = 64 * 1024**2

#: Findings that refuse the repository; the others are reported and the repository is attached inert.
_REFUSING: frozenset[FindingKind] = frozenset({"symlink_outside", "too_large"})


@dataclass(frozen=True, slots=True, order=True)
class Finding:
    kind: FindingKind
    #: Where, relative to the repository's root.
    path: str
    detail: str

    @property
    def refuses(self) -> bool:
        return self.kind in _REFUSING


@dataclass(frozen=True, slots=True)
class FormatReading:
    standing: FormatStanding
    #: The contract the repository is stamped with; None where it carries no stamp.
    recorded: str | None
    #: The `arch-repair upgrade` steps it still needs, by id; empty unless `upgradable`.
    upgrade_steps: tuple[str, ...] = ()
    #: Why an `invalid` or `too_new` repository is refused.
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Inspection:
    name: str
    #: The source as stated: a git address with its branch, or a folder under the engagements directory.
    source: str
    format: FormatReading
    findings: tuple[Finding, ...]
    #: The digest of every file's path and content, `.git/` apart: what was looked at.
    content: str

    @property
    def outcome(self) -> Outcome:
        if self.format.standing in ("too_new", "invalid") or any(finding.refuses for finding in self.findings):
            return "refused"
        if self.format.standing == "upgradable":
            return "upgradable"
        return "findings" if self.findings else "current"

    @property
    def read_only(self) -> bool:
        """An upgradable repository is served, and written to by nobody until its upgrade is accepted."""
        return self.outcome == "upgradable"

    @property
    def digest(self) -> str:
        """What the add is held to: the same name, source, content and outcome as when it was checked."""
        stated = {
            "name": self.name, "source": self.source, "content": self.content, "outcome": self.outcome,
            "format": [self.format.standing, self.format.recorded, list(self.format.upgrade_steps)],
            "findings": [[finding.kind, finding.path] for finding in sorted(self.findings)],
        }
        return hashlib.sha256(json.dumps(stated, sort_keys=True).encode("utf-8")).hexdigest()


def size_findings(file_sizes: Iterable[tuple[str, int]], *, total_bytes: int) -> tuple[Finding, ...]:
    """What exceeds the size limits, given each working-tree file's size and the repository's total."""
    sizes = list(file_sizes)
    too_large = [
        Finding("too_large", path, f"{size} bytes; a file may have at most {MAX_FILE_BYTES}.")
        for path, size in sizes if size > MAX_FILE_BYTES
    ]
    overall = [
        *([Finding("too_large", ".", f"{len(sizes)} files; a repository may hold at most {MAX_FILES}.")]
          if len(sizes) > MAX_FILES else []),
        *([Finding("too_large", ".", f"{total_bytes} bytes with its history; at most {MAX_TOTAL_BYTES}.")]
          if total_bytes > MAX_TOTAL_BYTES else []),
    ]
    return (*overall, *too_large[:20])


_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_GIT_SCHEMES = ("https://", "ssh://")


class SourceRefused(ValueError):
    """A name or a source that no repository is fetched for: said before anything is cloned or read."""

    def __init__(self, message: str, *, about: Literal["name", "source"] = "source") -> None:
        self.about: Literal["name", "source"] = about
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class GitSource:
    """A repository the deployment clones, with its machine account's credential, from `url`."""

    url: str
    branch: str

    @property
    def stated(self) -> str:
        return f"git {self.url} {self.branch}"

    @property
    def shown(self) -> str:
        """The source as a reader is shown it."""
        return f"{self.url} ({self.branch})"


@dataclass(frozen=True, slots=True)
class FolderSource:
    """A repository already on the host, in a folder under the deployment's engagements directory."""

    #: Relative to that directory.
    path: str

    @property
    def stated(self) -> str:
        return f"folder {self.path}"

    @property
    def shown(self) -> str:
        """The source as a reader is shown it: where the deployment keeps a repository is said nowhere."""
        return "a folder of the engagements directory"


EngagementSource = GitSource | FolderSource


def acceptable_name(name: str) -> str:
    """The name an engagement is addressed by (`/e/<name>/`), or refused."""
    if not _NAME.fullmatch(name) or name in (".", ".."):
        raise SourceRefused(
            "An engagement's name is 1 to 64 letters, digits, dots, hyphens or underscores, starting with a "
            "letter or digit; it is part of its address.", about="name",
        )
    return name


def git_source(url: str, branch: str) -> GitSource:
    """A git address over HTTPS or SSH. Plain HTTP would hand the machine account's credential to
    whoever is on the path, and a local path or `file://` would read the host's own files."""
    plain = url.strip()
    if not plain.startswith(_GIT_SCHEMES) or any(character.isspace() for character in plain):
        raise SourceRefused("A repository is cloned from an https:// or ssh:// address.")
    if not branch or branch.startswith("-") or ".." in branch or any(c.isspace() for c in branch):
        raise SourceRefused("That is not a branch name.")
    return GitSource(plain, branch)


def folder_source(path: str) -> FolderSource:
    """A folder named relative to the engagements directory, and inside it."""
    parts = PurePosixPath(path.strip()).parts
    if not parts or PurePosixPath(path).is_absolute() or ".." in parts or "\\" in path:
        raise SourceRefused("A folder is named relative to the engagements directory, and inside it.")
    return FolderSource(PurePosixPath(*parts).as_posix())
