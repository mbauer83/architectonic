"""Promotion write transactions: how a failed promotion leaves no trace of its own, and only of its own.

Every strategy keeps one journal — the files the act copied in, and the bytes of each file it changed as they
were before (`hold`) — and an abort undoes exactly that journal (`rollback`). Nothing else in the checkout is
touched: another writer of the enterprise checkout inside the act's bracket (git by hand, an editor, another
tool) keeps what it wrote.

* :class:`GitWorktreeTransaction` — the production strategy, on the enterprise working branch
  (``ensure_working_branch``). ``begin`` checkpoints the worktree, committing accumulated-but-unsaved prior
  work so a failed act cannot touch it; ``commit`` un-commits the checkpoint again so prior work stays
  "unsaved" as the accumulate-then-save lifecycle expects; ``abort`` undoes the journal and un-commits the
  checkpoint the same way — but only where HEAD is still at it. Where another writer committed meanwhile,
  HEAD is left where it is and the abort says so.

* :class:`FileBackupTransaction` — for callers whose enterprise root is not a git checkout (unit tests,
  ad-hoc roots): the journal alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from src.infrastructure.git.git_worktree_checkpoint import WorktreeCheckpoint
from src.infrastructure.write.artifact_write._promote_file_ops import rollback


class PromotionTransaction(Protocol):
    """Bracket for the enterprise-side writes of one act, and the journal of what it wrote."""

    #: The files the act copied in that were not there before.
    copied: list[Path]
    #: Each file the act changed or removed, with its bytes before (None: it did not exist).
    backups: list[tuple[Path, bytes | None]]

    def begin(self) -> None: ...

    def commit(self) -> None: ...

    def abort(self) -> tuple[str, ...]:
        """Undo what the journal says the act wrote; answer what could not be put back, in words."""
        ...


def hold(transaction: PromotionTransaction, path: Path) -> Path:
    """Journal `path` as about to be written by the act, once: its bytes now, or that it did not exist."""
    if all(held != path for held, _ in transaction.backups) and path not in transaction.copied:
        transaction.backups.append((path, path.read_bytes() if path.is_file() else None))
    return path


@dataclass
class FileBackupTransaction:
    """Restore the journal on abort; no-op bracket otherwise."""

    copied: list[Path] = field(default_factory=list)
    backups: list[tuple[Path, bytes | None]] = field(default_factory=list)

    def begin(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def abort(self) -> tuple[str, ...]:
        rollback(self.copied, self.backups)
        return ()


@dataclass
class GitWorktreeTransaction:
    """Checkpoint bracket on the enterprise working branch, undoing only what the act wrote."""

    enterprise_root: Path
    copied: list[Path] = field(default_factory=list)
    backups: list[tuple[Path, bytes | None]] = field(default_factory=list)
    #: What `begin` recorded, or None before it ran. One record rather than two loose commits, so
    #: "did begin happen" is one question and the branch cannot be dropped between the two.
    _checkpoint: WorktreeCheckpoint | None = None

    def begin(self) -> None:
        from src.infrastructure.git.git_worktree_checkpoint import checkpoint_worktree  # noqa: PLC0415

        self._checkpoint = checkpoint_worktree(self.enterprise_root)

    def commit(self) -> None:
        from src.infrastructure.git.git_worktree_checkpoint import release_worktree_checkpoint  # noqa: PLC0415

        if self._checkpoint is not None:
            release_worktree_checkpoint(self.enterprise_root, self._checkpoint)

    def abort(self) -> tuple[str, ...]:
        from src.infrastructure.git.git_worktree_checkpoint import release_unless_moved  # noqa: PLC0415

        if self._checkpoint is None:
            raise RuntimeError("GitWorktreeTransaction.abort called before begin")
        rollback(self.copied, self.backups, within=self.enterprise_root)
        moved = release_unless_moved(self.enterprise_root, self._checkpoint)
        return (moved,) if moved else ()
