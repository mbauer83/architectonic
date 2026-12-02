"""Writing the engagement into the rows of the SQLCipher store that record none (`engagement_assignment`).

Used by the store's upgrade on open, by its `assign_unassigned`, and so by a system administrator's
assignment. Uncommitted: the caller's transaction is the unit.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from src.domain.assurance.signals_schema import SIGNALS_ENGAGEMENT_KEYS
from src.domain.clock import utc_now_iso
from src.infrastructure.assurance._signals_migrations import apply_signals_migrations

#: The tables whose rows record the engagement they were made in, each with the column its id is in.
_ENGAGEMENT_KEYS = (
    ("assurance_groups", "group_id"), ("assurance_analyses", "analysis_id"), ("assurance_nodes", "node_id"),
    ("assurance_edges", "edge_id"),
)


def assign_unassigned(conn: Any, engagement: str, *, only: Collection[str] | None = None) -> int:
    """Give `engagement` to every row that records none — the security records' too, where the store holds
    them, brought to the schema that records it first; uncommitted. With `only`, just the groups, analyses,
    nodes, edges, snapshots and VEX assessments whose id is in it."""
    keys = _ENGAGEMENT_KEYS
    if _holds_security_records(conn):
        apply_signals_migrations(conn)
        _supersede_where_the_engagement_has_an_active_snapshot(conn, engagement, only)
        keys = (*keys, *SIGNALS_ENGAGEMENT_KEYS)
    if only is None:
        return sum(
            conn.execute(f"UPDATE {table} SET engagement = ? WHERE engagement IS NULL", (engagement,)).rowcount
            for table, _key in keys
        )
    ids = sorted(only)
    marks = ",".join("?" * len(ids))
    return sum(
        conn.execute(
            f"UPDATE {table} SET engagement = ? WHERE engagement IS NULL AND {key} IN ({marks})",
            (engagement, *ids),
        ).rowcount
        for table, key in keys
    ) if ids else 0


def _supersede_where_the_engagement_has_an_active_snapshot(
    conn: Any, engagement: str, only: Collection[str] | None,
) -> None:
    """An active snapshot with no engagement, of an anchor `engagement` already holds an active snapshot of, is
    superseded before it is given `engagement`: one active snapshot per element per engagement, and the one
    recorded with its engagement is the one ingested since engagements were recorded."""
    ids = sorted(only) if only is not None else None
    within = "" if ids is None else f" AND snapshot_id IN ({','.join('?' * len(ids))})"
    conn.execute(
        "UPDATE security_signal_snapshots SET status = 'superseded', superseded_at = ? "
        "WHERE engagement IS NULL AND status = 'active'" + within + " AND EXISTS (SELECT 1 FROM "
        "security_signal_snapshots AS held WHERE held.anchor_entity_id = security_signal_snapshots.anchor_entity_id "
        "AND held.engagement = ? AND held.status = 'active')",
        (utc_now_iso(), *(ids or ()), engagement),
    )


def _holds_security_records(conn: Any) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='security_signal_snapshots'",
    ).fetchone() is not None
