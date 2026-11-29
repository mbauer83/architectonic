"""The staging tree a transaction writes into.

It holds only what the transaction has named or listed, each as **a copy** of the live file made the
first time it is asked for. A read of a path nobody has staged falls through to nothing, which is why a
*named* file is staged where it is looked up (`stage_live_path`) and a directory **listing** goes
through `overlay_paths` rather than `Path.rglob` — see its docstring for what that cost.

**Copies, not links.** The tree used to hold a link to each live file, and three functions of the
standard library were replaced for the whole process (`Path.write_text`, `Path.unlink`, `os.rename`) to
copy a file before it was written through its link. Whatever wrote another way — `write_bytes`,
`os.replace`, `shutil`, a renderer's subprocess — wrote the live repository from inside a stage, and
nothing said so. A copy needs no such care: a write to it, by any means, is a write to the stage. It
costs nothing measurable; the files are small and the operations stage a handful.

What a transaction *removes* in its stage is recorded, so that a listing does not bring the file back
from the live tree: `record_removed` and `record_written`, called by `repository_files` and by a
transaction that publishes into this one.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from src.domain.repository.repo_layout import ARCH_REPO, DIAGRAM_CATALOG, MANAGED_INCLUDE_BASENAMES, TRANSACTIONS

_ACTIVE_STAGED_ROOTS: set[Path] = set()
_ACTIVE_LIVE_ROOTS: dict[Path, Path] = {}
_DELETED_RELPATHS: dict[Path, set[Path]] = {}
"""Paths unlinked or renamed away inside a staged root, so a listing does not resurrect them from
the live tree. Without this an overlay listing would report a file the transaction has deleted."""


class StagedWorkspace:
    """Symlink-backed staging tree with centralized copy-on-write materialization."""

    def __init__(self, *, live_root: Path, staged_root: Path) -> None:
        self.live_root = live_root
        self.staged_root = staged_root

    def create_mirror(self) -> None:
        self.staged_root.mkdir()
        _stage_repository_configuration(self.staged_root, self.live_root)
        # Diagram verification and publication must measure the same notation as the live preview.
        for name in MANAGED_INCLUDE_BASENAMES:
            relative = Path(DIAGRAM_CATALOG) / name
            stage_live_path(self.staged_root / relative, self.live_root / relative)

    def activate(self) -> None:
        staged_root = self.staged_root.resolve()
        _ACTIVE_STAGED_ROOTS.add(staged_root)
        _ACTIVE_LIVE_ROOTS[staged_root] = self.live_root.resolve()

    def deactivate(self) -> None:
        deactivate_staged_workspace(self.staged_root)



#: Where a transaction keeps its own staging trees, inside the configuration directory. Staging it
#: would stage the tree being created, and every other transaction's with it.
_TRANSACTION_STORAGE = TRANSACTIONS


def _stage_repository_configuration(staged_root: Path, live_root: Path) -> None:
    """Make the live repository's configuration readable under *staged_root*, file by file.

    Configuration is what an operation consults without having been told about it: the document
    types, the group registry, the attribute schemata. Readers find it by listing a directory or by
    asking whether a file exists, and a lazy tree answers both with "nothing" — so a batch saw a
    repository that declared no document types and refused every document, and read a group
    registry of synthesised defaults. It is staged when the tree is created because no operation
    names these paths first, and the cost is the size of the configuration, not of the repository.

    Directories are made and files are linked, never a directory linked whole: a write through a
    linked directory would land in the live repository, where a linked file is copied first.
    """
    live_config = live_root / ARCH_REPO
    if not live_config.is_dir():
        return
    for entry in sorted(live_config.iterdir()):
        if entry.name == _TRANSACTION_STORAGE:
            continue
        members = sorted(entry.rglob("*")) if entry.is_dir() else []
        for live_path in (entry, *members):
            stage_live_path(staged_root / live_path.relative_to(live_root), live_path)


@contextmanager
def staged_workspace_guard(staged_root: Path):
    """Keep *staged_root* among the active stages for the block. Nothing is intercepted: a stage holds
    copies, so a write into it needs no guarding."""
    _ACTIVE_STAGED_ROOTS.add(staged_root.resolve())
    yield


def deactivate_staged_workspace(staged_root: Path) -> None:
    root = staged_root.resolve()
    _ACTIVE_STAGED_ROOTS.discard(root)
    _ACTIVE_LIVE_ROOTS.pop(root, None)
    _DELETED_RELPATHS.pop(root, None)


def overlay_paths(root: Path, patterns: Sequence[str]) -> Iterator[Path]:
    """Every path under *root* matching *patterns*, as the repository would list it.

    Outside a staged transaction this is `rglob`. Inside one it is the union of what the staging
    tree holds and what the live repository holds, expressed as paths under *root* — so a caller
    that enumerates and then writes still writes into the staging tree.

    An operation that enumerates rather than naming its paths — "every outgoing file that references
    this entity", "every document linking to this file" — otherwise sees an *empty* repository
    inside a batch, because a lazy overlay populates itself only for paths something has already
    touched. That is how a rename in `artifact_bulk_write` renamed an entity and left every referrer
    naming the old slug, while the identical rename outside a batch was correct.

    Deletions the transaction has made are honoured: a file it unlinked is not listed again from the
    live tree.
    """
    seen: set[Path] = set()
    for pattern in patterns:
        for path in sorted(root.rglob(pattern)):
            if path not in seen:
                seen.add(path)
                yield path
    # *root* is usually a directory *inside* the staged root — a model root, the docs tree — so the
    # enclosing transaction is what has to be found, not `root` itself.
    enclosing = _enclosing_staged_root(root)
    if enclosing is None:
        return
    staged_root, live_root = enclosing
    live_dir = live_root / root.absolute().relative_to(staged_root.absolute())
    deleted = _DELETED_RELPATHS.get(staged_root, set())
    for pattern in patterns:
        for live_path in sorted(live_dir.rglob(pattern)):
            if live_path.relative_to(live_root) in deleted:
                continue
            staged_path = root / live_path.relative_to(live_dir)
            if staged_path not in seen:
                seen.add(staged_path)
                # Copied in as it is listed, so the caller can *read* it: a listed path that cannot
                # be opened is not a listing.
                stage_live_path(staged_path, live_path)
                yield staged_path


#: Directories never mirrored: git's own tree, and the transactions root itself — mirroring that
#: would walk the staging tree being created.
_SKELETON_EXCLUDED = frozenset({".git", ".arch-repo"})


def materialize_directory_skeleton(staged_root: Path) -> None:
    """Give *staged_root* the live repository's directory tree, leaving every file lazy.

    Called by the operations that need to *discover* where to look rather than to read a path they
    already name: building an index over a staged root walks `all_model_roots`, which asks
    `exists()` and `iterdir()`, gets an empty tree, finds no model roots, and answers every
    subsequent lookup `None`. `overlay_paths` cannot serve them — it lists files under a directory
    already known, and the directory is what is missing.

    Deliberately **not** part of creating the staging tree. Staging is O(1) by design and a fitness
    test holds it there; this is O(directories) and is paid by the caller that needs a full index,
    which is a whole-repository operation already. Directories are structure and cost one `mkdir`
    each; files stay copy-on-write.
    """
    enclosing = _enclosing_staged_root(staged_root)
    if enclosing is None:
        return
    _, live_root = enclosing
    for live_dir in sorted(p for p in live_root.rglob("*") if p.is_dir()):
        rel = live_dir.relative_to(live_root)
        if _SKELETON_EXCLUDED.intersection(rel.parts):
            continue
        (staged_root / rel).mkdir(parents=True, exist_ok=True)


def _enclosing_staged_root(path: Path) -> tuple[Path, Path] | None:
    """The (staged root, live root) pair whose staging tree contains *path*, if any."""
    for staged_root, live_root in _ACTIVE_LIVE_ROOTS.items():
        if _is_in_staged_root(path, staged_root):
            return staged_root, live_root
    return None


def live_root_for(path: Path) -> Path | None:
    """The live repository the staging tree containing *path* overlays, else None."""
    enclosing = _enclosing_staged_root(path)
    return None if enclosing is None else enclosing[1]


def record_removed(path: Path) -> None:
    """Note that the transaction whose stage holds *path* has removed it, so no listing brings it back."""
    for root in tuple(_ACTIVE_STAGED_ROOTS):
        if not _is_in_staged_root(path, root):
            continue
        rel = path.absolute().relative_to(root.absolute())
        _DELETED_RELPATHS.setdefault(root.resolve(), set()).add(rel)


def record_written(path: Path) -> None:
    """Note that *path* is there again in its stage: written after it was removed."""
    for root in tuple(_ACTIVE_STAGED_ROOTS):
        if not _is_in_staged_root(path, root):
            continue
        rel = path.absolute().relative_to(root.absolute())
        _DELETED_RELPATHS.get(root.resolve(), set()).discard(rel)


def stage_live_path(staged_path: Path, live_path: Path) -> Path:
    """Bring *live_path* into the stage at *staged_path*, as a copy, unless something is there already."""
    if staged_path.exists() or not live_path.exists():
        return staged_path
    staged_path.parent.mkdir(parents=True, exist_ok=True)
    if live_path.is_dir():
        staged_path.mkdir(exist_ok=True)
    else:
        shutil.copy2(live_path, staged_path)
    return staged_path


def stage_named_path(path: Path) -> Path:
    """*path*, a path in an active stage, with the live file it stands for brought in if it is not there
    — for a file about to be removed or renamed, which must exist in the stage for that to happen."""
    enclosing = _enclosing_staged_root(path)
    if enclosing is not None:
        staged_root, live_root = enclosing
        relative = path.absolute().relative_to(staged_root.absolute())
        if relative not in _DELETED_RELPATHS.get(staged_root, set()):
            stage_live_path(path, live_root / relative)
    return path


def _is_in_staged_root(path: Path, staged_root: Path) -> bool:
    try:
        path.absolute().relative_to(staged_root.absolute())
    except ValueError:
        return False
    return True
