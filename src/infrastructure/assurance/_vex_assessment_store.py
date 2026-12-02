"""SQLCipher/SQLite adapter for contextual VEX assessments.

VEX is run-independent: the key is (anchor, canonical component incl. version,
canonical vulnerability), and each engagement assesses it for itself, so revisions
are numbered per engagement. Revisions are immutable and append-only; each write
lands its hash-chained audit row in the SAME transaction (the audited-mutation
durability invariant).

An anchor is its stable key (`anchor_key`), as a snapshot's is: a revision is
recorded under it, and read under it whichever spelling a row was recorded in.
Rows an earlier version recorded under a full id, or under the id of a proxy standing for
the element, are read as their element's rather than rewritten, so their ids and audit
records stand as they were. Which proxies stand for an element is the served model's to
say (`anchor_reader.element_proxies`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Any, Callable

from src.domain.assurance.security_signal_snapshot import anchor_key
from src.domain.clock import utc_now_iso as _now_iso
from src.infrastructure.assurance._archive import append_audit_row
from src.infrastructure.assurance._signals_migrations import (
    apply_signals_migrations,
    apply_signals_pragmas,
)
from src.infrastructure.assurance.anchor_reader import element_proxies


def _stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
    return f"{prefix}@{digest}"


#: Rows recorded under one key in either spelling: the stable key, or a full id that extends it by a slug. The
#: pattern is a prefilter (GLOB, with the key's own wildcard characters bracketed); `_of_anchor` decides.
_SPELLING_SQL = "(anchor_entity_id = ? OR anchor_entity_id GLOB ?)"


def _anchor_sql(keys: frozenset[str]) -> str:
    return "(" + " OR ".join(_SPELLING_SQL for _key in keys) + ")"


def _anchor_params(keys: frozenset[str]) -> tuple[str, ...]:
    def spellings(key: str) -> tuple[str, str]:
        literal = "".join(f"[{c}]" if c in "*?[" else c for c in key)
        return key, f"{literal}.*"

    return tuple(param for key in sorted(keys) for param in spellings(key))


def _of_anchor(rows: list[Any], keys: frozenset[str]) -> list[Any]:
    """The rows whose anchor is the element `keys` name, by the same key the snapshots are stored under."""
    return [row for row in rows if anchor_key(str(row["anchor_entity_id"])) in keys]


class SQLCipherVexAssessmentStore:
    def __init__(
        self, conn_factory: Callable[[], Any], *, proxies_of: Callable[[str], Iterable[str]] = element_proxies,
    ) -> None:
        self._conn_factory = conn_factory
        #: The proxies standing for an element, by their own ids: rows kept under one are the element's.
        self._proxies_of = proxies_of

    def _element_keys(self, key: str) -> frozenset[str]:
        """The keys a row about the element `key` may be recorded under: its own, and its proxies'."""
        return frozenset({key, *(anchor_key(proxy) for proxy in self._proxies_of(key))})

    def _conn(self) -> Any:
        conn = self._conn_factory()
        if conn is None:
            raise RuntimeError("Assurance store is locked — cannot access VEX assessments.")
        apply_signals_pragmas(conn)
        apply_signals_migrations(conn)
        return conn

    def _begin(self, conn: Any) -> None:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except Exception:  # noqa: BLE001 — an implicit transaction is already open
            pass

    def record_vex_assessment(
        self,
        *,
        anchor_entity_id: str,
        canonical_component_id: str,
        canonical_vulnerability_id: str,
        vex_status: str,
        justification: str,
        author: str,
        source: str = "",
        engagement: str | None = None,
    ) -> dict[str, Any]:
        """Append one immutable VEX revision for the run-independent key, in `engagement` —
        revision number allocation, the row, and its audit record commit in
        ONE transaction. Revisions are numbered within the engagement."""
        anchor_entity_id = anchor_key(anchor_entity_id)
        keys = self._element_keys(anchor_entity_id)
        conn = self._conn()
        self._begin(conn)
        try:
            recorded = _of_anchor(conn.execute(
                f"SELECT anchor_entity_id, revision FROM vex_assessments WHERE {_anchor_sql(keys)} "
                "AND canonical_component_id=? AND canonical_vulnerability_id=? AND engagement IS ?",
                (*_anchor_params(keys), canonical_component_id, canonical_vulnerability_id, engagement),
            ).fetchall(), keys)
            revision = max((int(row["revision"]) for row in recorded), default=0) + 1
            # An engagement's revision is named apart from another's of the same number; one recorded under none
            # keeps the id it had before revisions were numbered per engagement.
            assessment_id = _stable_id(
                "VEX", anchor_entity_id, canonical_component_id,
                canonical_vulnerability_id, str(revision), *(() if engagement is None else (engagement,)),
            )
            created_at = _now_iso()
            conn.execute(
                "INSERT INTO vex_assessments "
                "(assessment_id, anchor_entity_id, canonical_component_id, "
                "canonical_vulnerability_id, revision, vex_status, justification, "
                "author, source, created_at, engagement) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (assessment_id, anchor_entity_id, canonical_component_id,
                 canonical_vulnerability_id, revision, vex_status, justification,
                 author, source, created_at, engagement),
            )
            append_audit_row(conn, "VEX_ASSESSMENT_RECORDED", payload={
                "assessment_id": assessment_id,
                "anchor_entity_id": anchor_entity_id,
                "canonical_component_id": canonical_component_id,
                "canonical_vulnerability_id": canonical_vulnerability_id,
                "revision": revision,
                "vex_status": vex_status,
            })
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return {"assessment_id": assessment_id, "revision": revision, "created_at": created_at}

    def list_vex_revisions(
        self,
        *,
        anchor_entity_id: str,
        canonical_component_id: str,
        canonical_vulnerability_id: str,
    ) -> list[dict[str, Any]]:
        keys = self._element_keys(anchor_key(anchor_entity_id))
        conn = self._conn()
        return _of_anchor(conn.execute(
            f"SELECT * FROM vex_assessments WHERE {_anchor_sql(keys)} AND "
            "canonical_component_id=? AND canonical_vulnerability_id=? ORDER BY revision, assessment_id",
            (*_anchor_params(keys), canonical_component_id, canonical_vulnerability_id),
        ).fetchall(), keys)

    def list_unassigned_assessments(self) -> list[dict[str, Any]]:
        """Every revision that records no engagement: made before assessments recorded one, and given one by a
        system administrator's assignment (`engagement_assignment`)."""
        conn = self._conn()
        return conn.execute(
            "SELECT * FROM vex_assessments WHERE engagement IS NULL ORDER BY assessment_id",
        ).fetchall()

    def list_anchor_assessments(self, anchor_entity_id: str) -> list[dict[str, Any]]:
        """Every revision for the anchor — callers pick current revisions per
        key AFTER exposure filtering (visibility before suppression)."""
        keys = self._element_keys(anchor_key(anchor_entity_id))
        conn = self._conn()
        return _of_anchor(conn.execute(
            f"SELECT * FROM vex_assessments WHERE {_anchor_sql(keys)} ORDER BY revision, assessment_id",
            _anchor_params(keys),
        ).fetchall(), keys)
