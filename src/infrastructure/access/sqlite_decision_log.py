"""The decision log on disk: one SQLite file beside the identity store, readable by its owner only.

Decisions are rows; allowed reads are one counter row per day, principal and resource, incremented in
place. Entries older than the deployment's retention are removed at start-up and by `arch-identity purge`.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

from src.application.access.decision_log import DecisionFilter, ReadCount, RecordedDecision
from src.domain.paging import Page, decode_cursor, effective_limit, encode_cursor

DECISION_LOG_FILE = "access-decisions.sqlite3"

_TABLES = (
    """CREATE TABLE IF NOT EXISTS decisions (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        at INTEGER NOT NULL,
        principal_id TEXT NOT NULL,
        token_id TEXT,
        operation_id TEXT NOT NULL,
        action TEXT NOT NULL,
        resource TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK (outcome IN ('allow', 'deny')),
        reason TEXT,
        determining TEXT NOT NULL
    ) STRICT""",
    "CREATE INDEX IF NOT EXISTS decisions_by_time ON decisions (at)",
    """CREATE TABLE IF NOT EXISTS read_counts (
        day INTEGER NOT NULL,
        principal_id TEXT NOT NULL,
        resource TEXT NOT NULL,
        count INTEGER NOT NULL,
        PRIMARY KEY (day, principal_id, resource)
    ) STRICT""",
)


def _position(cursor: str | None) -> tuple[int, int] | None:
    """The time and sequence a cursor continues after; None for no cursor or one this log did not issue."""
    key = decode_cursor(cursor)
    if key is None or len(key) != 2 or not all(part.isdigit() for part in key):
        return None
    return int(key[0]), int(key[1])


def _asked(only: DecisionFilter) -> tuple[str, tuple[object, ...]]:
    """`only` as a condition over the decisions and the values it is asked with. The condition is made of
    fixed text; what a reader stated is bound, never written into it."""
    conditions, values = ["1 = 1"], []
    for column, stated in (
        ("principal_id = ?", only.principal_id), ("outcome = ?", only.outcome),
        ("operation_id = ?", only.operation_id), ("at >= ?", only.since), ("at < ?", only.until),
    ):
        if stated is not None:
            conditions.append(column)
            values.append(stated)
    if only.engagement is not None:
        # The engine names a resource `Type::"<engagement>"` or `Type::"<engagement>/…"`.
        literal = only.engagement.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append("(resource LIKE ? ESCAPE '\\' OR resource LIKE ? ESCAPE '\\')")
        values += [f'%::"{literal}"', f'%::"{literal}/%']
    return " AND ".join(conditions), tuple(values)


class SqliteDecisionLog:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not path.exists():
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10.0)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")
        for statement in _TABLES:
            self._db.execute(statement)

    def record(self, decision: RecordedDecision) -> str:
        """Keep `decision`; its entry is named by the row's sequence, which orders the log within a second."""
        with self._lock:
            written = self._db.execute(
                "INSERT INTO decisions (at, principal_id, token_id, operation_id, action, resource, outcome, reason, "
                "determining) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    decision.at, decision.principal_id, decision.token_id, decision.operation_id, decision.action,
                    decision.resource, decision.outcome, decision.reason, json.dumps(list(decision.determining)),
                ),
            )
        return str(written.lastrowid)

    def count_read(self, *, day: int, principal_id: str, resource: str) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO read_counts (day, principal_id, resource, count) VALUES (?, ?, ?, 1) "
                "ON CONFLICT (day, principal_id, resource) DO UPDATE SET count = count + 1",
                (day, principal_id, resource),
            )

    def decisions(
        self, *, limit: int | None = None, cursor: str | None = None, only: DecisionFilter = DecisionFilter(),
    ) -> Page[RecordedDecision]:
        """One page of the decisions `only` asks for, newest first, cut after the one `cursor` names.

        The order is time, then the order of recording within a second — the row's sequence — so it is
        total, and a decision recorded while a reader pages is never served into a page already passed.
        `total` counts what `only` asks for, not the log.
        """
        size = effective_limit(limit)
        after = _position(cursor)
        asked, of = _asked(only)
        with self._lock:
            rows = self._db.execute(
                "SELECT sequence, at, principal_id, token_id, operation_id, action, resource, outcome, reason, "
                f"determining FROM decisions WHERE {asked} AND (? IS NULL OR (at, sequence) < (?, ?)) "
                "ORDER BY at DESC, sequence DESC LIMIT ?",
                (*of, None if after is None else 1, *(after or (0, 0)), size + 1),
            ).fetchall()
            total = self._db.execute(f"SELECT COUNT(*) FROM decisions WHERE {asked}", of).fetchone()[0]
        page = rows[:size]
        return Page(
            items=tuple(
                RecordedDecision(
                    at=row["at"], principal_id=row["principal_id"], token_id=row["token_id"],
                    operation_id=row["operation_id"], action=row["action"], resource=row["resource"],
                    outcome=row["outcome"], reason=row["reason"], determining=tuple(json.loads(row["determining"])),
                    entry_id=str(row["sequence"]),
                )
                for row in page
            ),
            next_cursor=(
                encode_cursor((str(page[-1]["at"]), str(page[-1]["sequence"]))) if len(rows) > size else None
            ),
            total=int(total),
        )

    def read_counts(
        self, *, since_day: int, limit: int | None = None, cursor: str | None = None,
        principal_id: str | None = None,
    ) -> Page[ReadCount]:
        """One page of the counts from `since_day` on, of `principal_id` alone where one is named: newest
        day first, then by principal and resource. `total` counts what was asked."""
        size = effective_limit(limit)
        key = decode_cursor(cursor)
        after = (int(key[0]), key[1], key[2]) if key is not None and len(key) == 3 and key[0].isdigit() else None
        with self._lock:
            rows = self._db.execute(
                "SELECT day, principal_id, resource, count FROM read_counts WHERE day >= ? AND "
                "(? IS NULL OR principal_id = ?) AND "
                "(? IS NULL OR day < ? OR (day = ? AND (principal_id, resource) > (?, ?))) "
                "ORDER BY day DESC, principal_id, resource LIMIT ?",
                (
                    since_day, principal_id, principal_id, None if after is None else 1,
                    *((after[0], *after) if after else (0, 0, "", "")), size + 1,
                ),
            ).fetchall()
            total = self._db.execute(
                "SELECT COUNT(*) FROM read_counts WHERE day >= ? AND (? IS NULL OR principal_id = ?)",
                (since_day, principal_id, principal_id),
            ).fetchone()[0]
        page = rows[:size]
        last = page[-1] if page else None
        return Page(
            items=tuple(ReadCount(row["day"], row["principal_id"], row["resource"], row["count"]) for row in page),
            next_cursor=(
                encode_cursor((str(last["day"]), last["principal_id"], last["resource"]))
                if last is not None and len(rows) > size else None
            ),
            total=int(total),
        )

    def drop_before(self, at: int) -> int:
        """Remove what is older than `at`; a day's read counts go once the whole day is."""
        with self._lock:
            dropped = self._db.execute("DELETE FROM decisions WHERE at < ?", (at,)).rowcount
            dropped += self._db.execute("DELETE FROM read_counts WHERE day + 86400 <= ?", (at,)).rowcount
        return int(dropped)

    def close(self) -> None:
        with self._lock:
            self._db.close()
