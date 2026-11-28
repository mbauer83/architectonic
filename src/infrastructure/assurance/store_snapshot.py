"""A consistent copy of the assurance store, taken while a backend may be writing to it.

The store runs in WAL mode: a commit lands in `<db>-wal` and reaches the database file only at a
checkpoint. Copying the files — even both of them — while a writer is active copies two moments, and a
checkpoint between the two copies leaves a log that does not belong to the database beside it.
`backup_store` is that file copy, and it is right only where nothing has the store open (a
reinitialisation, an upgrade checkpoint).

SQLite's online backup reads the database through the engine, log included, under its own locking, and
writes one self-contained file: what was committed when the copy finished, and nothing half-written.
Under SQLCipher both ends must carry the same key, so the copy is encrypted exactly as the store is and
opens with the key the deployment already holds. A restore puts the file back as `store.db`.
"""

from __future__ import annotations

import os
from contextlib import closing
from pathlib import Path
from typing import Any

from src.infrastructure.assurance import _credential_accounts as accounts
from src.infrastructure.assurance import _db_key_guard
from src.infrastructure.assurance._store_hold import OpenStoreHold


class SnapshotRefused(RuntimeError):
    """No copy was written; the message says why."""


def snapshot_store(db_path: Path, to: Path) -> Path:
    """Write a consistent, encrypted copy of the store at `db_path` to the new file `to`."""
    if not db_path.exists():
        raise SnapshotRefused(f"No store at {db_path}. Run `arch-assurance init` first.")
    key = accounts.read(accounts.DB_KEY, db_path)
    if key is None:
        raise SnapshotRefused(
            f"The key of the store at {db_path} is not available to this process, so it cannot read the "
            "store to copy it. Run this where the backend runs, as its user."
        )
    try:
        os.close(os.open(to, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError as exc:
        raise SnapshotRefused(f"{to} exists; a snapshot is written to a new file") from exc
    # A shared hold, as any opener takes: a reinitialisation or a key rotation cannot replace the file
    # while it is being read, and this copy does not stop the backend from writing.
    hold = OpenStoreHold(db_path)
    hold.take()
    try:
        _copy(db_path, to, key)
    except Exception:
        to.unlink(missing_ok=True)
        raise
    finally:
        hold.release()
    if not _db_key_guard.key_opens_store(to, key):
        to.unlink(missing_ok=True)
        raise SnapshotRefused(f"The copy written to {to} did not open with the store's key; it was removed.")
    return to


def _copy(db_path: Path, to: Path, key: str) -> None:
    with closing(_keyed(db_path, key)) as source, closing(_keyed(to, key)) as target:
        source.backup(target)
        # One file, whatever the source's journal mode: the copy must not need a log beside it.
        target.execute("PRAGMA journal_mode = DELETE")


def _keyed(path: Path, key: str) -> Any:
    import sqlcipher3  # type: ignore[import-untyped]  # noqa: PLC0415

    conn = sqlcipher3.connect(str(path), timeout=30.0)
    conn.execute(f"PRAGMA key = '{key}'")
    return conn
