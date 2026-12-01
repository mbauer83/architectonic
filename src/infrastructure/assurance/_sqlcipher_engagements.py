"""Writing the engagement into the rows of the SQLCipher store that record none (`engagement_assignment`).

Used by the store's upgrade on open, by its `assign_unassigned`, and so by a system administrator's
assignment. Uncommitted: the caller's transaction is the unit.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from src.domain.assurance.signals_schema import SIGNALS_ENGAGEMENT_TABLES
from src.infrastructure.assurance._signals_migrations import apply_signals_migrations

#: The tables whose rows record the engagement they were made in, each with the column its id is in.
_ENGAGEMENT_KEYS = (
    ("assurance_analyses", "analysis_id"), ("assurance_nodes", "node_id"), ("assurance_edges", "edge_id"),
)
_ENGAGEMENT_TABLES = tuple(table for table, _key in _ENGAGEMENT_KEYS)


def assign_unassigned(conn: Any, engagement: str, *, only: Collection[str] | None = None) -> int:
    """Give `engagement` to every row that records none — the security records' too, where the store holds
    them, brought to the schema that records it first; uncommitted. With `only`, just the analyses, nodes and
    edges whose id is in it."""
    if only is not None:
        ids = sorted(only)
        marks = ",".join("?" * len(ids))
        return sum(
            conn.execute(
                f"UPDATE {table} SET engagement = ? WHERE engagement IS NULL AND {key} IN ({marks})",
                (engagement, *ids),
            ).rowcount
            for table, key in _ENGAGEMENT_KEYS
        ) if ids else 0
    tables = _ENGAGEMENT_TABLES
    if _holds_security_records(conn):
        apply_signals_migrations(conn)
        tables = (*tables, *SIGNALS_ENGAGEMENT_TABLES)
    return sum(
        conn.execute(f"UPDATE {table} SET engagement = ? WHERE engagement IS NULL", (engagement,)).rowcount
        for table in tables
    )


def _holds_security_records(conn: Any) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='security_signal_snapshots'",
    ).fetchone() is not None
