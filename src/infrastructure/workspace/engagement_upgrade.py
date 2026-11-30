"""Running the `arch-repair upgrade` steps for an attached engagement: on a copy to review them, on the
repository to accept them, and committing and publishing what they wrote.

The review copies the working tree (not its history) into a staging folder beside it, applies the steps
there with the same machinery `arch-repair upgrade --commit` uses, and compares the two trees file by
file; each changed file is put under the step whose finding named it, or under the format stamp.
"""

from __future__ import annotations

import difflib
import secrets
import shutil
from pathlib import Path

from src.application.engagements.upgrade import FileChange, Published, StepChange, UpgradeReview
from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import FORMAT_CONTRACT_VERSION, build_registry
from src.infrastructure.artifact_index.bootstrap import close_shared_indexes_under
from src.infrastructure.git._git_command import ask_origin, push_to_origin, run_repo_git
from src.infrastructure.git.git_work_commits import commit_format_upgrade
from src.infrastructure.repository_upgrade.config_store import read_format_contract_version
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter
from src.infrastructure.workspace.engagement_inspector import software_version

_GIT = ".git"
_STAMP = "format-contract-stamp"


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink() and _GIT not in path.relative_to(root).parts
    }


def _diff(path: str, before: bytes | None, after: bytes | None) -> str:
    if before is None:
        return f"added ({len(after or b'')} bytes)"
    if after is None:
        return "removed"
    lines = difflib.unified_diff(
        before.decode("utf-8", "replace").splitlines(keepends=True),
        after.decode("utf-8", "replace").splitlines(keepends=True), f"a/{path}", f"b/{path}",
    )
    return "".join(lines)


def _apply(root: Path) -> dict[str, tuple[str, str]]:
    """Apply every due step to `root`; which step, and how described, named each location it wrote."""
    report = apply_repository(
        FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root), registry=build_registry(),
        software_version=software_version(),
    )
    if report.has_errors:
        detail = "; ".join(result.detail or result.finding.description for result in report.results
                           if result.outcome == "error")
        raise RuntimeError(f"The upgrade could not be applied: {detail}")
    return {
        result.finding.location: (result.finding.step_id, result.finding.rewrite_summary or result.finding.description)
        for result in report.results if result.outcome == "applied"
    }


class RepositoryUpgrade:
    def review(self, name: str, root: Path) -> UpgradeReview:
        staging = root.parent / f".upgrade-review-{secrets.token_hex(6)}"
        try:
            shutil.copytree(root, staging, symlinks=True, ignore=shutil.ignore_patterns(_GIT))
            named = _apply(staging)
            before, after = _files(root), _files(staging)
        finally:
            close_shared_indexes_under(staging)
            shutil.rmtree(staging, ignore_errors=True)
        by_step: dict[str, tuple[str, list[FileChange]]] = {}
        for path in sorted(set(before) | set(after)):
            if before.get(path) == after.get(path):
                continue
            step_id, description = named.get(path, (_STAMP, "the format contract the repository is stamped with"))
            change = FileChange(path, _diff(path, before.get(path), after.get(path)))
            by_step.setdefault(step_id, (description, []))[1].append(change)
        steps = tuple(StepChange(step, description, tuple(files)) for step, (description, files) in by_step.items())
        return UpgradeReview(name, read_format_contract_version(root), FORMAT_CONTRACT_VERSION, steps)

    def apply(self, root: Path) -> None:
        try:
            _apply(root)
        finally:
            close_shared_indexes_under(root)


class GitUpgradePublisher:
    """Commits as the deployment's machine account and pushes with its held credential."""

    def commit(self, root: Path, message: str, trailers: tuple[str, ...]) -> str:
        return commit_format_upgrade(root, message, trailers=trailers)

    def publish(self, root: Path, *, fallback_branch: str) -> Published:
        rc, remotes, _ = run_repo_git(root, "remote")
        if rc != 0 or "origin" not in remotes.split():
            return "local"
        if push_to_origin(root)[0] == 0:
            return "pushed"
        rc, _, stderr = push_to_origin(root, "origin", f"HEAD:refs/heads/{fallback_branch}")
        if rc != 0:
            raise RuntimeError(f"The upgrade was committed and could not be pushed: {stderr}")
        return "branch"

    def merged(self, root: Path) -> bool:
        rc, remotes, _ = run_repo_git(root, "remote")
        if rc != 0 or "origin" not in remotes.split():
            return True
        ask_origin(root, "fetch", "origin")
        return run_repo_git(root, "merge-base", "--is-ancestor", "HEAD", "@{upstream}")[0] == 0
