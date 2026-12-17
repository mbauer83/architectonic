"""Looking at a repository on disk before it is attached as an engagement: its format, what it carries,
and a digest of its content. Nothing here writes to it or runs anything it names.

The format is read by the `arch-repair upgrade` machinery itself — the stamp, and each registered step's
`detect()` — so "upgradable" here names exactly the steps that command would apply.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

from src.application.repository_confinement import is_within
from src.application.repository_upgrade.evaluate import evaluate_repository
from src.application.repository_upgrade.registry import (
    FORMAT_CONTRACT_VERSION,
    build_registry,
    stamped_by_a_newer_product,
)
from src.domain.repository.engagement_inspection import (
    MAX_FILE_BYTES,
    Finding,
    FormatReading,
    Inspection,
    size_findings,
)
from src.domain.repository.repo_layout import ARCH_REPO, MODEL
from src.infrastructure.artifact_index.bootstrap import close_shared_indexes_under
from src.infrastructure.product_version import product_version
from src.infrastructure.repository_upgrade.config_store import read_format_contract_version
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView

_GIT = ".git"
#: Git configuration that names a program for git to run. Inert under this product's git processes, and
#: reported, so that whoever attaches the repository knows it was there.
_RUNS_A_PROGRAM = ("fsmonitor", "hookspath", "sshcommand", "askpass", "editor", "pager")


def _entries(root: Path) -> Iterator[tuple[Path, bool]]:
    """Every file and link under `root`, without following a link; with whether it lies in `.git/`."""
    for directory, folders, files in os.walk(root, followlinks=False):
        here = Path(directory)
        in_git = here == root / _GIT or (root / _GIT) in here.parents
        linked = [folder for folder in folders if (here / folder).is_symlink()]
        for name in (*files, *linked):
            yield here / name, in_git


def _format(root: Path) -> FormatReading:
    if not (root / MODEL).is_dir():
        reason = f"It has no `{MODEL}/` folder: it is not an architecture repository."
        return FormatReading("invalid", None, reason=reason)
    recorded = read_format_contract_version(root)
    if recorded is not None and stamped_by_a_newer_product(recorded):
        reason = f"It is stamped with format contract {recorded}; this product reads {FORMAT_CONTRACT_VERSION}."
        return FormatReading("too_new", recorded, reason=reason)
    try:
        report = evaluate_repository(
            FilesystemRepoUpgradeView(root), registry=build_registry(), software_version=product_version(),
        )
    finally:
        close_shared_indexes_under(root)
    steps = tuple(report.unapplied_required_steps)
    return FormatReading("upgradable" if steps else "current", recorded, upgrade_steps=steps)


def _git_configuration(root: Path) -> tuple[Finding, ...]:
    config = root / _GIT / "config"
    try:
        text = config.read_text(encoding="utf-8", errors="replace").casefold() if config.is_file() else ""
    except OSError:
        text = ""
    named = sorted({key for key in _RUNS_A_PROGRAM if key in text})
    hooks = root / _GIT / "hooks"
    kept = sorted(path.name for path in hooks.iterdir() if not path.name.endswith(".sample")) if hooks.is_dir() else []
    return tuple(
        [Finding("git_configuration_inert", ".git/config", f"names {key}; not run by this product") for key in named]
        + [Finding("git_configuration_inert", f".git/hooks/{hook}", "a hook; not run by this product") for hook in kept]
    )


def inspect_repository(root: Path, *, name: str, source: str) -> Inspection:
    """What `root` is found to be, offered as the engagement `name` from `source`."""
    root = root.resolve()
    content, sizes, outside, total = hashlib.sha256(), [], [], 0
    for path, in_git in sorted(_entries(root)):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            if not is_within(path, root):
                outside.append(Finding("symlink_outside", relative, "a link that resolves outside the repository"))
            content.update(f"link {relative} {os.readlink(path)}\n".encode())
            continue
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            if in_git:
                # Git's own short-lived files — a maintenance or index lock, a temporary pack — come and go
                # while git runs, so one listed a moment ago may be gone. It was never the repository's.
                continue
            raise
        total += size
        if in_git:
            continue
        sizes.append((relative, size))
        content.update(f"file {relative} {size}\n".encode())
        content.update(hashlib.sha256(path.read_bytes()).digest() if size <= MAX_FILE_BYTES else b"too large")
    access = root / ARCH_REPO / "access"
    ignored = "access files; repositories grant nothing, and they are ignored"
    reported = [Finding("access_files", f"{ARCH_REPO}/access", ignored)] if access.exists() else []
    findings = (*outside, *size_findings(sizes, total_bytes=total), *reported, *_git_configuration(root))
    # A repository that links outside itself is not read further: the format's reading follows links.
    reading = _format(root) if not outside else FormatReading(
        "invalid", read_format_contract_version(root), reason="It links outside itself; its format was not read.",
    )
    return Inspection(name, source, reading, tuple(sorted(findings)), content.hexdigest())
