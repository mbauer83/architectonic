"""`arch-assurance backup` copies the store consistently while a backend keeps writing to it.

The store runs in WAL mode. A copy of its files taken while a writer is active copies two moments, and
the deployment's backup runs while the backend serves. The snapshot reads the store through SQLite's
online backup instead, so it holds every commit made before it began, and nothing half-written.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from src.infrastructure.assurance import _credential_accounts as accounts
from src.infrastructure.assurance.store_snapshot import SnapshotRefused, snapshot_store
from tests.support.assurance_store_template import provision_store, unlocked_store_at

sqlcipher3 = pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")


def _read(db: Path, keyed_like: Path, query: str) -> list[object]:
    conn = sqlcipher3.connect(str(db))
    try:
        conn.execute(f"PRAGMA key = '{accounts.read(accounts.DB_KEY, keyed_like)}'")
        return [row[0] for row in conn.execute(query)]
    finally:
        conn.close()


def _rows(db: Path, keyed_like: Path) -> list[int]:
    return [int(str(n)) for n in _read(db, keyed_like, "SELECT n FROM probe ORDER BY n")]


def test_a_snapshot_during_writes_holds_every_earlier_commit_and_only_whole_ones(tmp_path: Path) -> None:
    db = tmp_path / "store.db"
    with unlocked_store_at(db) as store:
        conn = store.unlocked_connection()
        # Commits stay in the log, as they do between a backend's checkpoints.
        conn.execute("PRAGMA wal_autocheckpoint = 0")
        conn.execute("CREATE TABLE probe(n INTEGER PRIMARY KEY)")
        conn.commit()
        committed: list[int] = []
        snapshot_taken = threading.Event()
        stop = threading.Event()

        def write() -> None:
            writer = store.unlocked_connection()
            n = 0
            while not stop.is_set():
                n += 1
                writer.execute("INSERT INTO probe(n) VALUES (?)", (n,))
                writer.commit()
                committed.append(n)
                if n == 200:
                    snapshot_taken.set()

        thread = threading.Thread(target=write)
        thread.start()
        try:
            assert snapshot_taken.wait(30), "the writer did not get going"
            before = len(committed)
            snapshot = snapshot_store(db, tmp_path / "copy.db")
            after = len(committed)
        finally:
            stop.set()
            thread.join(30)

    held = _rows(snapshot, keyed_like=db)
    assert before <= len(held) <= after
    assert held == list(range(1, len(held) + 1)), "the copy is not one moment of the store"
    assert not snapshot.with_name(snapshot.name + "-wal").exists(), "the copy needs a log beside it"


def test_the_copy_is_one_file_that_needs_no_log(tmp_path: Path) -> None:
    """A restore puts back `store.db` alone, so the copy must not be a database in write-ahead mode."""
    db = tmp_path / "store.db"
    with unlocked_store_at(db) as store:
        conn = store.unlocked_connection()
        conn.execute("PRAGMA wal_autocheckpoint = 0")
        conn.execute("CREATE TABLE probe(n INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO probe(n) VALUES (1)")
        conn.commit()
        snapshot = snapshot_store(db, tmp_path / "copy.db")

    assert _read(snapshot, db, "PRAGMA journal_mode") == ["delete"]
    assert _rows(snapshot, keyed_like=db) == [1]


def test_the_copy_is_encrypted_with_the_stores_key(tmp_path: Path) -> None:
    db = provision_store(tmp_path / "store.db")

    snapshot = snapshot_store(db, tmp_path / "copy.db")

    with pytest.raises(sqlcipher3.DatabaseError):
        sqlcipher3.connect(str(snapshot)).execute("SELECT count(*) FROM sqlite_master").fetchone()


def test_an_existing_file_is_not_overwritten(tmp_path: Path) -> None:
    db = provision_store(tmp_path / "store.db")
    existing = tmp_path / "copy.db"
    existing.write_text("someone else's\n", encoding="utf-8")

    with pytest.raises(SnapshotRefused):
        snapshot_store(db, existing)

    assert existing.read_text(encoding="utf-8") == "someone else's\n"


def test_without_the_key_nothing_is_written(tmp_path: Path) -> None:
    db = provision_store(tmp_path / "store.db")
    accounts.clear(accounts.DB_KEY, db)

    with pytest.raises(SnapshotRefused, match="key"):
        snapshot_store(db, tmp_path / "copy.db")

    assert not (tmp_path / "copy.db").exists()
