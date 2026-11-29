"""Policy activations on disk: one SQLite file beside the identity store, readable by its owner only.

Each activation is a row holding the policy text, what it was evaluated with, who activated it, and the
grid snapshot as JSON. Rows are appended; only the newest row's held-back cells are ever amended.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from src.application.access.activation import Activation, ActivationRecord, Pair, Subject
from src.application.access.activation_history import ActivationEntry
from src.application.access.grants import Grant
from src.application.access.scope_mask import Cell
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import PrincipalId

POLICY_ACTIVATIONS_FILE = "access-policies.sqlite3"

_TABLE = """CREATE TABLE IF NOT EXISTS activations (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    at INTEGER NOT NULL,
    by TEXT NOT NULL,
    policies TEXT NOT NULL,
    policy_digest TEXT NOT NULL,
    schema_digest TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    cells TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    awaiting TEXT NOT NULL,
    evaluated_as TEXT NOT NULL
) STRICT"""


def _cell(cell: Cell) -> list[Any]:
    return [cell.repository, cell.space, cell.kind, cell.artifact_type]


def _pairs(pairs: frozenset[Pair]) -> str:
    return json.dumps(sorted([*_cell(cell), action] for cell, action in pairs), default=str)


def _read_pairs(text: str) -> frozenset[Pair]:
    return frozenset((Cell(*row[:4]), row[4]) for row in json.loads(text))


def _subject(subject: Subject) -> dict[str, Any]:
    return {
        "label": subject.label, "principal_id": subject.principal_id,
        "system_administrator": subject.system_administrator,
        "groups": sorted(subject.groups),
        "grants": [[grant.subject_kind, grant.subject_id, grant.role, grant.scope.text] for grant in subject.grants],
    }


def _read_subject(record: dict[str, Any]) -> Subject:
    return Subject(
        label=record["label"], principal_id=PrincipalId(record["principal_id"]),
        system_administrator=record["system_administrator"], groups=frozenset(record["groups"]),
        grants=tuple(
            Grant(kind, who, role, GrantScope.from_text(scope)) for kind, who, role, scope in record["grants"]
        ),
    )


class SqlitePolicyActivations:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        # Not write-ahead logging: an activation is a rare write, and without a separate log file the
        # database file alone is the whole store, so a backup that copies it has every activation.
        self._db.execute("PRAGMA journal_mode = DELETE")
        self._db.execute("PRAGMA synchronous = FULL")
        self._db.execute(_TABLE)

    def latest(self) -> ActivationRecord | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM activations ORDER BY sequence DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return ActivationRecord(
            policies=row["policies"],
            activation=Activation(row["policy_digest"], row["schema_digest"], row["engine_version"]),
            by=row["by"],
            at=row["at"],
            cells=tuple(Cell(*cell) for cell in json.loads(row["cells"])),
            snapshot=tuple(
                (_read_subject(entry["subject"]), _read_pairs(json.dumps(entry["permitted"])))
                for entry in json.loads(row["snapshot"])
            ),
            awaiting=_read_pairs(row["awaiting"]),
            evaluated_as=row["evaluated_as"],
        )

    def record(self, record: ActivationRecord) -> None:
        snapshot = json.dumps([
            {"subject": _subject(subject), "permitted": json.loads(_pairs(permitted))}
            for subject, permitted in record.snapshot
        ])
        with self._lock:
            self._db.execute(
                "INSERT INTO activations (at, by, policies, policy_digest, schema_digest, engine_version, cells, "
                "snapshot, awaiting, evaluated_as) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.at, record.by, record.policies, record.activation.policy_digest,
                    record.activation.schema_digest, record.activation.engine_version,
                    json.dumps([_cell(cell) for cell in record.cells]), snapshot, _pairs(record.awaiting),
                    record.evaluated_as,
                ),
            )

    def amend_latest(self, *, awaiting: frozenset[Pair], evaluated_as: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE activations SET awaiting = ?, evaluated_as = ? "
                "WHERE sequence = (SELECT MAX(sequence) FROM activations)",
                (_pairs(awaiting), evaluated_as),
            )

    def history(self) -> tuple[ActivationEntry, ...]:
        with self._lock:
            rows = self._db.execute(
                "SELECT sequence, at, by, policy_digest, schema_digest, engine_version, awaiting "
                "FROM activations ORDER BY sequence"
            ).fetchall()
        return tuple(
            ActivationEntry(
                sequence=row["sequence"], at=row["at"], by=row["by"], policy_digest=row["policy_digest"],
                schema_digest=row["schema_digest"], engine_version=row["engine_version"],
                held_back=len(json.loads(row["awaiting"])),
            )
            for row in rows
        )

    def policies_at(self, sequence: int) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT policies FROM activations WHERE sequence = ?", (sequence,)).fetchone()
        return str(row["policies"]) if row is not None else None

    def count(self) -> int:
        with self._lock:
            return int(self._db.execute("SELECT COUNT(*) FROM activations").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._db.close()
