"""Changing a file of the repository: the calls an operation of this package makes to do it.

An operation writes, removes and renames the repository's files through these functions and not
through `Path` or `os` directly, for one reason. A write by someone whose role is confined to a space is
judged, on everything it changes, where its transaction is published — so every change it makes must be
made in a transaction's stage. These functions are where that is held: while the writer bound to the
unit of work is confined, a change to a file that is not in a stage is refused, here, before it is made.

Nothing is refused for a writer of the whole engagement, or for work no writer was bound for: such a
write is not held to a space, and the operations that write the repository in place for them — group
operations, promotion, repairs — go on as they do.

So this is a net, not the rule. The rule is that an operation open to a confined writer publishes
through a transaction, and the catalog says which those are. The net is what makes a mistake there a
refusal and not a change nobody judged. Publication itself — the transaction installing what was
staged — does not pass here; it is the other owner of writing repository files, and the only one that
writes the live tree for a confined writer.
"""

from __future__ import annotations

import os
from pathlib import Path

from src.application.artifacts.visibility import writer_scope
from src.application.artifacts.write_effects import OutsideYourScope
from src.infrastructure.atomic_file import write_atomic
from src.infrastructure.write.artifact_write.staged_workspace import (
    live_root_for,
    record_removed,
    record_written,
    stage_named_path,
)


def refuse_an_unjudged_change(path: Path) -> None:
    """Raise where a confined writer's change to `path` would not be judged: it is not in a stage."""
    if writer_scope().is_unrestricted or live_root_for(path) is not None:
        return
    raise OutsideYourScope(1)


def _in_its_directory(path: Path) -> Path:
    """*path*, with its directory made where it lies in a stage: a stage holds only what was asked for,
    and the directory of a file not yet asked for is not there."""
    if live_root_for(path) is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_file(path: Path, text: str) -> None:
    refuse_an_unjudged_change(path)
    _in_its_directory(path).write_text(text, encoding="utf-8")
    record_written(path)


def write_file_atomically(path: Path, text: str) -> None:
    """`write_file`, by `atomic_file`'s replacement: a reader never sees the file half written."""
    refuse_an_unjudged_change(path)
    write_atomic(path, text)
    record_written(path)


def write_file_bytes(path: Path, content: bytes) -> None:
    refuse_an_unjudged_change(path)
    _in_its_directory(path).write_bytes(content)
    record_written(path)


def remove_file(path: Path, *, missing_ok: bool = False) -> None:
    """Remove the file. In a stage, a file the stage has not been asked for yet is brought in first, so
    that what is there to remove is what the repository holds — and its removal is recorded."""
    refuse_an_unjudged_change(path)
    stage_named_path(path).unlink(missing_ok=missing_ok)
    record_removed(path)


def rename_file(source: Path, destination: Path) -> None:
    refuse_an_unjudged_change(source)
    refuse_an_unjudged_change(destination)
    os.rename(str(stage_named_path(source)), str(destination))
    record_removed(source)
    record_written(destination)
