"""Publishing a transaction that changes exactly one file, without a log.

A transaction keeps a log — a synced copy of every file it will install and an intent naming them — so
that a crash between the first file and the last can be finished afterwards: all of the change or none
of it. With one file there is no "between". The file is written beside its destination and renamed over
it, and a rename is all or nothing by itself; a deletion is one unlink. After a crash of this process
the repository holds the old file or the new one, whole, and there is nothing left to finish. The
staging directory that remains holds no intent, and recovery discards a transaction without one.

**What a one-file write promises is what it always promised.** `atomic_file` states it: a write of a
single file pays for atomic replacement and not for surviving a power loss, which is what a commit of
several files syncs for. A single write published this way is that same replacement, so it keeps that
promise and does not start paying for the other: measured on a copy of the self-model, the log and its
syncs made one write take 0.13 s where the replacement takes a few milliseconds.

What is kept is everything the decision rests on:

* the writer's scope is judged first, before anything is written, as for every transaction;
* the destination must be in the state the transaction was computed from, or already in its target
  state — anything else is somebody else's change and is refused, as in the logged path.

Not for a transaction that moves a git ref with its files, or one of several files: those are the log's,
with its syncs.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from pathlib import Path

from src.application.artifacts.write_effects import refuse_effects_outside_the_writers_scope
from src.config.workspace_paths import infer_repo_scope
from src.infrastructure.atomic_file import replace_atomic
from src.infrastructure.write.artifact_write.m4_transaction import (
    ManifestEntry,
    TransactionManifest,
    TransactionRecoveryError,
    hash_file,
)


def needs_no_log(manifest: TransactionManifest) -> bool:
    return len(manifest.entries) == 1 and manifest.ref is None


def publish_one_file(
    *, repo_root: Path, staged_root: Path, entry: ManifestEntry, rebuild_index: Callable[[], object],
    maintenance: Collection[str] = (),
) -> None:
    """Install or remove the one file `entry` names, from the staged tree, and tell the index."""
    refuse_effects_outside_the_writers_scope(
        repo_root, infer_repo_scope(repo_root.resolve()), [entry.dest], maintenance=maintenance,
    )
    dest, source = repo_root / entry.dest, staged_root / entry.dest
    current = hash_file(dest) if dest.exists() else "absent"
    if current not in {entry.prior_hash_or_absent, entry.target_hash}:
        raise TransactionRecoveryError(f"Third state for {entry.dest}: {current}")
    if current != entry.target_hash:
        if entry.kind == "delete":
            dest.unlink(missing_ok=True)
        else:
            replace_atomic(dest, source)
    rebuild_index()
