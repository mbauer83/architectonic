from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Literal, cast

from src.application.artifacts.neighbour_walk import element_adjacency, neighbours_by_distance
from src.domain.ontology_representation.artifact_types import (
    ArtifactSummary,
    ConnectionRecord,
    DiagramRecord,
    DocumentRecord,
    EntityRecord,
)


class CandidateListMixin:
    def list_entities(
        self,
        *,
        artifact_type: str | None = None,
        domain: str | None = None,
        subdomain: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[EntityRecord]:
        owner = cast(Any, self)
        live = [
            rec for rec in owner._live.list_entities(
                artifact_type=artifact_type, domain=domain, subdomain=subdomain, status=status, group=group,
            )
            if rec.artifact_id not in owner._deleted_entities
        ]
        overlay = [
            rec for rec in owner._entities.values()
            if _matches_entity_filter(rec, artifact_type, domain, subdomain, status, group)
        ]
        return [rec for rec in (owner._map_entity(r) for r in live) if rec is not None] + overlay

    def list_connections(
        self,
        *,
        conn_type: str | None = None,
        source: str | None = None,
        target: str | None = None,
        status: str | None = None,
        group: str | None = None,
    ) -> list[ConnectionRecord]:
        owner = cast(Any, self)
        live = [
            rec for rec in owner._live.list_connections(
                conn_type=conn_type, source=source, target=target, status=status, group=group,
            )
            if rec.artifact_id not in owner._deleted_connections
        ]
        overlay = [
            rec for rec in owner._connections.values()
            if _matches_connection_filter(rec, conn_type, source, target, status, group)
        ]
        return [rec for rec in (owner._map_connection(r) for r in live) if rec is not None] + overlay

    def list_diagrams(
        self, *, diagram_type: str | None = None, status: str | None = None, group: str | None = None
    ) -> list[DiagramRecord]:
        owner = cast(Any, self)
        live = [
            rec for rec in owner._live.list_diagrams(diagram_type=diagram_type, status=status, group=group)
            if rec.artifact_id not in owner._deleted_diagrams
        ]
        overlay = [
            rec for rec in owner._diagrams.values()
            if (diagram_type is None or rec.diagram_type == diagram_type)
            and (status is None or rec.status == status)
            and (group is None or rec.group == group)
        ]
        return [rec for rec in (owner._map_diagram(r) for r in live) if rec is not None] + overlay

    def list_documents(
        self, *, doc_type: str | None = None, status: str | None = None, group: str | None = None
    ) -> list[DocumentRecord]:
        owner = cast(Any, self)
        live = [
            rec for rec in owner._live.list_documents(doc_type=doc_type, status=status, group=group)
            if rec.artifact_id not in owner._deleted_documents
        ]
        overlay = [
            rec for rec in owner._documents.values()
            if (doc_type is None or rec.doc_type == doc_type)
            and (status is None or rec.status == status)
            and (group is None or rec.group == group)
        ]
        return [rec for rec in (owner._map_document(r) for r in live) if rec is not None] + overlay


class StagedRelationReads:
    """The relation reads a walk or a projection asks of the stage, answered over what it staged.

    They passed straight to the live index, so inside a write a relation the write had deleted was
    still listed by its type and still joined two neighbours: a scope-bound diagram re-projected after
    the deletion drew it again.
    """

    def _overlaid(
        self, live: Iterable[ConnectionRecord], wanted: Callable[[ConnectionRecord], bool]
    ) -> list[ConnectionRecord]:
        """*live* less what the stage set aside, and the staged relations *wanted* picks."""
        owner = cast(Any, self)
        kept = (owner._map_connection(rec) for rec in live if rec.artifact_id not in owner._deleted_connections)
        return [rec for rec in kept if rec is not None] + [rec for rec in owner._connections.values() if wanted(rec)]

    def list_connections_by_types(self, types: frozenset[str]) -> list[ConnectionRecord]:
        live = cast(Any, self)._live.list_connections_by_types(types)
        return self._overlaid(live, lambda rec: rec.conn_type in types)

    def list_connections_by_types_for_entities(
        self, types: frozenset[str], entity_ids: list[str] | set[str] | frozenset[str],
    ) -> list[ConnectionRecord]:
        live = cast(Any, self)._live.list_connections_by_types_for_entities(types, entity_ids)
        ends = frozenset(entity_ids)
        return self._overlaid(live, lambda rec: rec.conn_type in types and bool({rec.source, rec.target} & ends))

    def find_neighbors(self, entity_id: str, *, max_hops: int = 1, conn_type: str | None = None) -> dict[str, set[str]]:
        owner = cast(Any, self)
        if not owner._deleted_connections and not owner._connections:
            return owner._live.find_neighbors(entity_id, max_hops=max_hops, conn_type=conn_type)
        edges = element_adjacency(owner.list_connections(conn_type=conn_type), {}, None)
        return neighbours_by_distance(entity_id, max_hops, lambda at: edges.get(at, ()))


class LiveReads:
    """The reads a stage answers from the live repository, unchanged by what is staged: the short-id
    housekeeping, an artifact's read model and summary, and the counts. A write asks none of them about
    what it has itself staged."""

    def reconcile_short_id(self, short: str) -> None:
        cast(Any, self)._live.reconcile_short_id(short)

    def scan_duplicate_short_ids(self) -> dict[str, list[Path]]:
        return cast(Any, self)._live.scan_duplicate_short_ids()

    def read_artifact(
        self,
        artifact_id: str,
        *,
        mode: Literal["summary", "full"] = "summary",
        section: str | None = None,
    ):
        return cast(Any, self)._live.read_artifact(artifact_id, mode=mode, section=section)

    def summarize_artifact(self, artifact_id: str) -> ArtifactSummary | None:
        return cast(Any, self)._live.summarize_artifact(artifact_id)

    def read_entity_context(self, artifact_id: str):
        return cast(Any, self)._live.read_entity_context(artifact_id)

    def stats(self) -> dict[str, object]:
        return cast(Any, self)._live.stats()

    def candidate_connections_for_entities(self, entity_ids: list[str]):
        return cast(Any, self)._live.candidate_connections_for_entities(entity_ids)

    def connection_counts(self) -> dict[str, tuple[int, int, int]]:
        return cast(Any, self)._live.connection_counts()

    def connection_counts_for(self, entity_id: str) -> tuple[int, int, int]:
        return cast(Any, self)._live.connection_counts_for(entity_id)

    def connection_counts_for_entities(self, entity_ids: list[str] | set[str] | frozenset[str]):
        return cast(Any, self)._live.connection_counts_for_entities(entity_ids)


def _matches_entity_filter(
    rec: EntityRecord,
    artifact_type: str | None,
    domain: str | None,
    subdomain: str | None,
    status: str | None,
    group: str | None,
) -> bool:
    return (
        (artifact_type is None or rec.artifact_type == artifact_type)
        and (domain is None or rec.domain == domain)
        and (subdomain is None or rec.subdomain == subdomain)
        and (status is None or rec.status == status)
        and (group is None or rec.group == group)
    )


def _matches_connection_filter(
    rec: ConnectionRecord,
    conn_type: str | None,
    source: str | None,
    target: str | None,
    status: str | None,
    group: str | None,
) -> bool:
    return (
        (conn_type is None or rec.conn_type == conn_type)
        and (source is None or rec.source == source)
        and (target is None or rec.target == target)
        and (status is None or rec.status == status)
        and (group is None or rec.group == group)
    )


def matches_connection(
    rec: ConnectionRecord,
    entity_id: str,
    direction: Literal["any", "outbound", "inbound"],
    conn_type: str | None,
) -> bool:
    return (conn_type is None or rec.conn_type == conn_type) and (
        direction == "any"
        and entity_id in {rec.source, rec.target}
        or direction == "outbound"
        and rec.source == entity_id
        or direction == "inbound"
        and rec.target == entity_id
    )
