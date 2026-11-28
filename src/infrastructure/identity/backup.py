"""A consistent copy of the databases of the identity directory, taken while the backend runs.

The identity store and the decision log keep a write-ahead log, so their newest writes are in a second
file and a copy of the database file alone is a copy of an earlier state. SQLite's online backup reads the
database through the engine — log included, under its locking — and writes one self-contained file, which
is what a restore puts back.

The revocation journal and the pepper file are not databases and are not copied here: the journal lives on
another volume by design, and the pepper belongs with the deployment's secrets.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path


class BackupRefused(Exception):
    """The destination cannot take a backup; the message says why."""


def back_up_databases(directory: Path, to: Path) -> tuple[Path, ...]:
    """Copy every database in `directory` into `to`, each as one whole file. Returns the files written."""
    directory, to = directory.resolve(), to.resolve()
    if to == directory or directory in to.parents:
        raise BackupRefused("the backup goes somewhere other than the identity directory itself")
    to.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(to.iterdir()):
        raise BackupRefused(f"{to} is not empty; a backup is written into a directory of its own")
    written = []
    for source_path in sorted(directory.glob("*.sqlite3")):
        target_path = to / source_path.name
        os.close(os.open(target_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with (
            closing(sqlite3.connect(f"file:{source_path}?mode=ro", uri=True, timeout=30.0)) as source,
            closing(sqlite3.connect(target_path)) as target,
        ):
            source.backup(target)
            # One file, whatever the source's journal mode was: the copy must not need a log beside it.
            target.execute("PRAGMA journal_mode = DELETE")
        written.append(target_path)
    return tuple(written)
