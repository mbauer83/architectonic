from __future__ import annotations

import filecmp
import shutil
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from src.config.repo_paths import DIAGRAM_CATALOG, DOCS, MODEL, PROJECTS
from src.infrastructure.artifact_index.bootstrap import close_shared_indexes_under
from src.infrastructure.write.artifact_write.one_file_publication import needs_no_log, publish_one_file
from src.infrastructure.write.write_journal_file import journal_published_write

from .m4_transaction import (
    ChangeKind,
    GitRefTransition,
    ManifestEntry,
    TransactionManifest,
    ensure_transactions_root,
    hash_file,
    publish_transaction,
    write_transaction_intent,
)
from .staged_workspace import StagedWorkspace, deactivate_staged_workspace, staged_workspace_guard

#: The subtrees an artifact write may change inside a staged transaction: where entities,
#: connections, documents and diagrams live. **Not** "repository content" — that is everything but
#: declared runtime state (`_git_command.CONTENT_PATHSPEC`) and is what git is asked about. This is
#: narrower on purpose: it is a write permission, and a batch has no business replacing the
#: repository's configuration or a scratchpad, which is saved whole by its own repository under its
#: own concurrency token. A list of members is right here for the reason it is wrong there — a
#: directory the layout gains later should stay out of a batch's reach until someone decides it is in.
_MANAGED_SUBTREES = (MODEL, DOCS, DIAGRAM_CATALOG, PROJECTS)


@dataclass(frozen=True)
class BatchCommitResult:
    changed_paths: list[Path]
    deleted_paths: list[Path]


@dataclass(frozen=True)
class StagingDirectory:
    path: Path

    def cleanup(self) -> None:
        deactivate_staged_workspace(self.path / "staged")
        # Before the tree goes: an operation may have asked for an index of its staged root.
        close_shared_indexes_under(self.path)
        if (self.path / "intent").exists():
            return
        # Not synced: a staging directory that a crash brings back holds no intent, and recovery
        # discards one that does not.
        shutil.rmtree(self.path, ignore_errors=True)


def create_staging_repo(
    repo_root: Path,
    *,
    on_boundary: Callable[[str], None] | None = None,
) -> tuple[StagingDirectory, Path]:
    # Nothing here is synced. Until an intent is installed a transaction has changed nothing, so a
    # staging directory lost in a crash is a transaction that did not happen. The directory is made
    # durable where it starts to matter: with the intent (`write_transaction_intent`).
    transactions = ensure_transactions_root(repo_root)
    transaction_dir = transactions / uuid.uuid4().hex
    transaction_dir.mkdir()
    if on_boundary is not None:
        on_boundary("transaction_dir_created")

    staged_root = transaction_dir / "staged"
    workspace = StagedWorkspace(live_root=repo_root, staged_root=staged_root)
    workspace.create_mirror()
    workspace.activate()
    return StagingDirectory(transaction_dir), staged_root


def staged_write_guard(staged_root: Path):
    return staged_workspace_guard(staged_root)


def commit_staged_repo(
    *,
    live_root: Path,
    staged_root: Path,
    touched_paths: set[Path],
    rebuild_index: Callable[[BatchCommitResult], object],
    ref_transition: GitRefTransition | None = None,
    on_boundary: Callable[[str], None] | None = None,
    log_one_file: bool = True,
    exempt_paths: Collection[Path] = (),
    maintained_paths: Collection[Path] = (),
    kept: Collection[str] = (),
) -> BatchCommitResult:
    """Publish what the stage changed among `touched_paths`, then journal it for the save that commits it.

    `maintained_paths` are those of the touched paths that were rewritten as maintenance and not asked
    for; `kept`, the diagrams the write left referring to what it deleted. Both are the journal's only.
    """
    transaction_dir = staged_root.parent
    entries, result = _derive_manifest_from_touched_paths(
        live_root=live_root,
        staged_root=staged_root,
        touched_paths=touched_paths,
    )
    manifest = TransactionManifest(entries=entries, ref=ref_transition)
    # As the manifest names them: relative to the root, whichever of the two trees they were reported in.
    exempt = {
        relpath.as_posix() for path in exempt_paths
        if (relpath := _managed_relpath(path, live_root=live_root, staged_root=staged_root)) is not None
    }
    if not log_one_file and needs_no_log(manifest):
        publish_one_file(
            repo_root=live_root, staged_root=staged_root, entry=entries[0],
            rebuild_index=lambda: rebuild_index(result), exempt=exempt,
        )
        _journal(live_root, staged_root, entries, maintained_paths, kept)
        return result
    write_transaction_intent(
        repo_root=live_root,
        transaction_dir=transaction_dir,
        staged_root=staged_root,
        manifest=manifest,
        on_boundary=on_boundary,
        exempt=exempt,
    )
    publish_transaction(
        repo_root=live_root,
        transaction_dir=transaction_dir,
        manifest=manifest,
        rebuild_index=lambda: rebuild_index(result),
        on_boundary=on_boundary,
    )
    _journal(live_root, staged_root, entries, maintained_paths, kept)
    return result


def _journal(
    live_root: Path, staged_root: Path, entries: list[ManifestEntry], maintained_paths: Collection[Path],
    kept: Collection[str],
) -> None:
    """After the files are published, never before: a crash between leaves a change without its record,
    not a record of a change that did not happen."""
    maintained = {
        relpath.as_posix() for path in maintained_paths
        if (relpath := _managed_relpath(path, live_root=live_root, staged_root=staged_root)) is not None
    }
    published = {entry.dest for entry in entries}
    journal_published_write(
        live_root, changed=published - maintained, maintained=published & maintained, kept=kept,
    )


class UnrepresentableChangeError(RuntimeError):
    """A staged change the manifest cannot carry, so the commit must not proceed.

    The manifest is derived from the paths a write reported touching, and only the managed subtrees
    can appear in it. A touched path outside them used to be dropped here without a word: the write
    had already happened in the staged root and had already answered `wrote: true`, the verification
    passed, and the change simply never reached the live repository. A silent partial commit is the
    one outcome a transaction must never produce, so it fails instead.

    No operation reaches this today — bulk write and bulk delete are the only users of the staged
    transaction and every path they touch is under `model/`, `docs/`, `diagram-catalog/` or
    `projects/`. It is a guard against the next one, and against the class of report that reads
    "it said it wrote and nothing was on disk".
    """


def _derive_manifest_from_touched_paths(
    *,
    live_root: Path,
    staged_root: Path,
    touched_paths: set[Path],
) -> tuple[list[ManifestEntry], BatchCommitResult]:
    resolved = {
        path: _managed_relpath(path, live_root=live_root, staged_root=staged_root)
        for path in touched_paths
    }
    unrepresentable = sorted(str(path) for path, relpath in resolved.items() if relpath is None)
    if unrepresentable:
        raise UnrepresentableChangeError(
            "the commit manifest cannot carry these staged changes, so none of the batch is "
            f"published: {', '.join(unrepresentable)}. Only {', '.join(_MANAGED_SUBTREES)} are "
            "managed by a staged transaction."
        )
    relpaths = sorted({relpath for relpath in resolved.values() if relpath is not None})
    entries: list[ManifestEntry] = []
    changed_paths: list[Path] = []
    deleted_paths: list[Path] = []

    for relpath in relpaths:
        staged_path = staged_root / relpath
        live_path = live_root / relpath
        if staged_path.exists():
            if live_path.exists() and filecmp.cmp(live_path, staged_path, shallow=False):
                continue
            prior = hash_file(live_path) if live_path.exists() else "absent"
            kind: ChangeKind = "replace" if live_path.exists() else "create"
            entries.append(
                ManifestEntry(
                    kind=kind,
                    dest=relpath.as_posix(),
                    target_hash=hash_file(staged_path),
                    prior_hash_or_absent=prior,
                    payload=f"payloads/{len(entries):06d}",
                )
            )
            changed_paths.append(live_path)
        elif live_path.exists():
            entries.append(
                ManifestEntry(
                    kind="delete",
                    dest=relpath.as_posix(),
                    target_hash="absent",
                    prior_hash_or_absent=hash_file(live_path),
                    payload=None,
                )
            )
            deleted_paths.append(live_path)

    return entries, BatchCommitResult(changed_paths=changed_paths, deleted_paths=deleted_paths)


def _derive_manifest(
    *,
    live_root: Path,
    staged_root: Path,
) -> tuple[list[ManifestEntry], BatchCommitResult]:
    live_files = _managed_files(live_root)
    staged_files = _managed_files(staged_root)
    entries: list[ManifestEntry] = []
    changed_paths: list[Path] = []
    deleted_paths: list[Path] = []

    for relpath in sorted(staged_files):
        staged_path = staged_root / relpath
        live_path = live_root / relpath
        if relpath in live_files and filecmp.cmp(live_path, staged_path, shallow=False):
            continue
        prior = hash_file(live_path) if live_path.exists() else "absent"
        kind: ChangeKind = "replace" if live_path.exists() else "create"
        entries.append(
            ManifestEntry(
                kind=kind,
                dest=relpath.as_posix(),
                target_hash=hash_file(staged_path),
                prior_hash_or_absent=prior,
                payload=f"payloads/{len(entries):06d}",
            )
        )
        changed_paths.append(live_path)

    for relpath in sorted(live_files - staged_files):
        live_path = live_root / relpath
        entries.append(
            ManifestEntry(
                kind="delete",
                dest=relpath.as_posix(),
                target_hash="absent",
                prior_hash_or_absent=hash_file(live_path),
                payload=None,
            )
        )
        deleted_paths.append(live_path)

    return entries, BatchCommitResult(changed_paths=changed_paths, deleted_paths=deleted_paths)


def _managed_files(repo_root: Path) -> set[Path]:
    files: set[Path] = set()
    for subtree in _MANAGED_SUBTREES:
        root = repo_root / subtree
        if not root.exists():
            continue
        files.update(path.relative_to(repo_root) for path in root.rglob("*") if path.is_file())
    return files


def _managed_relpath(path: Path, *, live_root: Path, staged_root: Path) -> Path | None:
    resolved = path.resolve()
    for root in (staged_root.resolve(), live_root.resolve()):
        try:
            relpath = resolved.relative_to(root)
        except ValueError:
            continue
        return relpath if _is_managed_relpath(relpath) else None
    return None


def _is_managed_relpath(relpath: Path) -> bool:
    return bool(relpath.parts) and relpath.parts[0] in _MANAGED_SUBTREES


# ── Answers from a staged write, addressed to the live repository ─────────────────────────────────
# The staging copy is gone when a caller reads the answer, so every place it names is restated
# against the live root. One owner for bulk writes and canvas saves.


def path_in_live(path_value: object, *, staged_root: Path, live_root: Path) -> object:
    """A staged path as the live path; anything else unchanged."""
    if not isinstance(path_value, str):
        return path_value
    try:
        return str(live_root / Path(path_value).relative_to(staged_root))
    except ValueError:
        return path_value


def location_in_live(location: object, staged_root: Path, live_root: Path) -> object:
    """An issue's location is a path, optionally followed by a position inside the file."""
    staged = str(staged_root)
    if isinstance(location, str) and location.startswith(staged):
        return f"{live_root}{location[len(staged):]}"
    return location


def text_in_live(text: str, staged_root: Path, live_root: Path) -> str:
    """Free text, such as a warning, that may name staged paths anywhere in it."""
    return text.replace(f"{staged_root}/", f"{live_root}/")

