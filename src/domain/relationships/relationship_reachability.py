"""Bounded, deterministic enumeration of ephemeral derived relationships."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from time import monotonic
from typing import Literal

from src.domain.modules.module_catalog import ModuleCatalog
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, EntityTypeInfo
from src.domain.relationships.path_key import PathStep, path_key
from src.domain.relationships.relationship_derivation import (
    DerivedStep,
    OrientedRelation,
    compose_either_way,
    rules_by_roles,
)
from src.domain.relationships.relationship_path_reconstruction import (
    PathDerivationOutcome,
    RelationshipPathReadAccess,
    oriented_relation,
    shared_entity_info,
)
from src.domain.relationships.relationship_path_reconstruction import (
    derive_relationship_for_path as _derive_relationship_for_path,
)
from src.domain.viewpoints.viewpoint_criteria import IncidentDirection
from src.domain.viewpoints.viewpoint_evaluation_context import CriteriaReadAccess


class _MemoizedReadAccess:
    """Wraps a `CriteriaReadAccess` with a cache scoped to one `RelationshipEnumeration` —
    safe because the read-model never changes while one is in use. Without this,
    `_adjacent_connections` re-fetches the same entity's connections from the underlying
    (dual-repo, thread-dispatched) store every time that entity is revisited across different
    partial BFS paths; for a bounded traversal that is genuinely the standard graph-search
    invariant every BFS/Dijkstra/A* relies on (each node's adjacency list is read at most
    once), not an optional optimization — without it, redundant re-fetching turns a
    bounded-hop traversal into work proportional to the number of *paths* examined rather
    than the number of *entities* touched.

    Correctness depends entirely on this cache never outliving one read of an unchanging
    model: construct it only inside `RelationshipEnumeration`, which lives for one derivation
    or one viewpoint execution, and never store either on a longer-lived object. A cache that
    outlives that read would observe stale reads across write events."""

    def __init__(self, inner: CriteriaReadAccess) -> None:
        self._inner = inner
        self._entities: dict[str, EntityRecord | None] = {}
        self._connections: dict[str, ConnectionRecord | None] = {}
        self._adjacency: dict[tuple[str, str, str | None], list[ConnectionRecord]] = {}

    def get_entity(self, artifact_id: str) -> EntityRecord | None:
        if artifact_id not in self._entities:
            self._entities[artifact_id] = self._inner.get_entity(artifact_id)
        return self._entities[artifact_id]

    def get_connection(self, artifact_id: str) -> ConnectionRecord | None:
        if artifact_id not in self._connections:
            self._connections[artifact_id] = self._inner.get_connection(artifact_id)
        return self._connections[artifact_id]

    def find_connections_for(
        self,
        entity_id: str,
        *,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
    ) -> list[ConnectionRecord]:
        key = (entity_id, direction, conn_type)
        if key not in self._adjacency:
            self._adjacency[key] = self._inner.find_connections_for(entity_id, direction=direction, conn_type=conn_type)
        return self._adjacency[key]

DerivationCertaintyPolicy = Literal["certain_only", "include_potential"]

DERIVED_CONNECTION_ID_PREFIX = "derived::"


def is_derived_connection_id(artifact_id: str) -> bool:
    """Whether ``artifact_id`` is a synthetic derived-relationship id
    (``derived::<type-slug>::<path-key>``) rather than a real, persisted connection —
    never written to a model file, the artifact index, or a ``CandidateSet``."""
    return artifact_id.startswith(DERIVED_CONNECTION_ID_PREFIX)


def derive_relationship_for_path(
    path_key: str,
    *,
    read_access: RelationshipPathReadAccess,
    registries: ModuleCatalog,
) -> PathDerivationOutcome:
    """Reconstruct one recorded relationship-derivation witness path."""
    return _derive_relationship_for_path(path_key, read_access=read_access, registries=registries)


@dataclass(frozen=True)
class DerivationBounds:
    max_hops: int
    max_relationships: int
    # `max_relationships` alone doesn't track real cost: a multi-anchor query (e.g. every
    # motivation-domain entity in a repo) can legitimately produce thousands of distinct
    # derived relationships in about a second of real work — rejecting it outright at an
    # arbitrary result count throws away a perfectly tractable query. The time budget is the
    # PRACTICAL limit (graceful: stop and return whatever's found so far, flagged
    # `truncated`); `max_relationships` stays only as a hard memory-protection ceiling that
    # should not realistically fire once a time budget is in place.
    time_budget_seconds: float = 2.0


@dataclass(frozen=True)
class RelationshipDerivationRequest:
    anchors: frozenset[str]
    direction: IncidentDirection
    certainty: DerivationCertaintyPolicy
    bounds: DerivationBounds


@dataclass(frozen=True)
class DerivedRelationship:
    artifact_id: str
    source_id: str
    target_id: str
    connection_type: str
    certainty: Literal["certain", "potential"]
    hops: int
    via_connection_ids: tuple[str, ...]
    path_key: str


@dataclass(frozen=True)
class DerivedRelationshipSet:
    relationships: tuple[DerivedRelationship, ...]
    # True when the time budget (not the hard `max_relationships` ceiling) stopped the
    # search early — `relationships` is a genuine, correct partial result (every entry in it
    # was validly composed), just not necessarily complete.
    truncated: bool = False


class DerivationLimitError(ValueError):
    """Raised before returning a partial derived-relationship set."""

    def __init__(self, maximum: int) -> None:
        super().__init__(f"relationship derivation exceeded the configured limit of {maximum}")
        self.maximum = maximum


@dataclass(frozen=True)
class _FrontierItem:
    relation: OrientedRelation
    path: tuple[tuple[str, Literal["fwd", "rev"]], ...]
    used_connection_ids: frozenset[str]


def derive_relationships(
    request: RelationshipDerivationRequest,
    *,
    read_access: CriteriaReadAccess,
    registries: ModuleCatalog,
    now: Callable[[], float] = monotonic,
    checkpoint: Callable[[], None] | None = None,
) -> DerivedRelationshipSet:
    """Enumerate bounded relationship compositions adjacent to the requested anchors."""
    enumeration = RelationshipEnumeration(
        request.certainty,
        request.bounds.max_hops,
        request.bounds.max_relationships,
        read_access=read_access,
        registries=registries,
        now=now,
        checkpoint=checkpoint,
    )
    return enumeration.derive(request.anchors, request.direction, request.bounds.time_budget_seconds)


class RelationshipEnumeration:
    """The bounded compositions reachable from a seed that may grow, each enumerated once.

    `derive` answers one request: the relationships incident to its anchors. A later request
    over anchors the seed does not hold yet enumerates only what they add — the start
    connections of their own neighbourhood — and a request over anchors it holds enumerates
    nothing. Every composition is kept by its own (source, target), not only those incident to
    the anchors asked about so far, so an answer is the one a fresh derivation over the same
    anchors would give: an enumeration started from more start connections holds every path
    a fresh one would, and no other path between the same endpoints.

    Once a run stops at its time budget the enumeration is incomplete and stays so; a later
    request reads what was found, flagged ``truncated``, and does not start another search.

    It holds a memoized read of the model (`_MemoizedReadAccess`), so it lives no longer than
    one read of a model that does not change: one derivation, or one viewpoint execution."""

    def __init__(
        self,
        certainty: DerivationCertaintyPolicy,
        max_hops: int,
        max_relationships: int,
        *,
        read_access: CriteriaReadAccess,
        registries: ModuleCatalog,
        now: Callable[[], float] = monotonic,
        checkpoint: Callable[[], None] | None = None,
    ) -> None:
        self._certainty = certainty
        self._max_hops = max_hops
        self._max_relationships = max_relationships
        self._now = now
        self._checkpoint = checkpoint
        # Every helper below reads the same handful of entities'/connections' adjacency
        # repeatedly as the BFS revisits them across different partial paths — memoizing here
        # is what makes this cost proportional to entities touched, not paths examined.
        self._read = _MemoizedReadAccess(read_access)
        self._entity_types = registries.all_entity_types()
        self._connection_types = registries.all_connection_types()
        ontologies = registries.all_ontologies().values()
        self._rules_by_role = rules_by_roles(tuple(rule for module in ontologies for rule in module.derivation_rules))
        self._restrictions = tuple(rule for module in ontologies for rule in module.derivation_restrictions)
        self._permitted = registries.aggregated_permitted_relationships()
        self._seed: set[str] = set()
        self._started: set[str] = set()
        self._queue: deque[_FrontierItem] = deque()
        self._seen_paths: set[tuple[str, ...]] = set()
        self._best: dict[tuple[str, str], DerivedRelationship] = {}
        self._touching: dict[str, set[tuple[str, str]]] = {}
        self._truncated = False

    def derive(
        self, anchors: frozenset[str], direction: IncidentDirection, time_budget_seconds: float
    ) -> DerivedRelationshipSet:
        """The relationships incident to *anchors* in *direction*, one per entity pair."""
        if self._checkpoint is not None:
            self._checkpoint()
        if self._max_hops < 2 or not anchors:
            return DerivedRelationshipSet(())
        added = anchors - self._seed
        if added and not self._truncated:
            self._seed |= added
            self._queue.extend(self._start_items(frozenset(added)))
            self._run(anchors, direction, time_budget_seconds)
        return DerivedRelationshipSet(self._incident(anchors, direction), truncated=self._truncated)

    def _start_items(self, anchors: frozenset[str]) -> Iterable[_FrontierItem]:
        for item in _initial_frontier(
            anchors, self._max_hops, self._read, self._entity_types, self._connection_types, self._checkpoint
        ):
            connection_id = item.path[0][0]
            if connection_id not in self._started:
                self._started.add(connection_id)
                yield item

    def _run(self, anchors: frozenset[str], direction: IncidentDirection, time_budget_seconds: float) -> None:
        checkpoint, queue = self._checkpoint, self._queue
        # The memory ceiling counts what the request asks about, as a derivation over its anchors alone would.
        counted = {_pair(key) for key in self._best if _matches_direction(*key, anchors, direction)}
        start_time = self._now()
        while queue:
            if checkpoint is not None:
                checkpoint()
            if self._now() - start_time > time_budget_seconds:
                self._truncated = True
                return
            current = queue.popleft()
            if len(current.path) >= self._max_hops:
                continue
            for connection in _adjacent_connections(current.relation, self._read, checkpoint):
                if connection.artifact_id in current.used_connection_ids:
                    continue
                step = self._step(current.relation, connection)
                if step is None or (step.certainty == "potential" and self._certainty == "certain_only"):
                    continue
                path = current.path + ((connection.artifact_id, "fwd"),)
                path_ids = tuple(item[0] for item in path)
                if path_ids in self._seen_paths:
                    continue
                self._seen_paths.add(path_ids)
                used = current.used_connection_ids | {connection.artifact_id}
                queue.append(_FrontierItem(_derived_relation(step, path), path, used))
                self._record(step, path)
                if _matches_direction(step.source_id, step.target_id, anchors, direction):
                    counted.add(_pair((step.source_id, step.target_id)))
                if len(counted) > self._max_relationships:
                    raise DerivationLimitError(self._max_relationships)

    def _step(self, relation: OrientedRelation, connection: ConnectionRecord) -> DerivedStep | None:
        next_relation = oriented_relation(connection, self._read, self._entity_types, self._connection_types)
        if next_relation is None:
            return None
        intermediate = shared_entity_info(relation, next_relation, self._read, self._entity_types)
        if intermediate is None:
            return None
        return compose_either_way(
            relation, next_relation, intermediate, self._rules_by_role, self._permitted, self._restrictions
        )

    def _record(self, step: DerivedStep, path: tuple[tuple[str, Literal["fwd", "rev"]], ...]) -> None:
        path_key = _path_key(path)
        candidate = DerivedRelationship(
            f"derived::{step.connection_type.artifact_type}::{path_key}",
            step.source_id,
            step.target_id,
            step.connection_type.artifact_type,
            step.certainty,
            len(path),
            tuple(item[0] for item in path),
            path_key,
        )
        key = (candidate.source_id, candidate.target_id)
        existing = self._best.get(key)
        if existing is None:
            self._touching.setdefault(key[0], set()).add(key)
            self._touching.setdefault(key[1], set()).add(key)
        if existing is None or _is_better(candidate, existing):
            self._best[key] = candidate

    def _incident(self, anchors: frozenset[str], direction: IncidentDirection) -> tuple[DerivedRelationship, ...]:
        # One derived relationship per unordered entity PAIR, not per (pair, connection_type) —
        # composing the same two elements through several intermediate paths can yield several
        # plausible relationship types (e.g. both a derived aggregation and a derived
        # association), but only the single best-evidenced one is a real finding; the rest are
        # alternate explanations of the same underlying fact, not additional relationships.
        chosen: dict[tuple[str, str], DerivedRelationship] = {}
        for anchor in anchors:
            for key in self._touching.get(anchor, ()):
                if not _matches_direction(*key, anchors, direction):
                    continue
                candidate, pair = self._best[key], _pair(key)
                existing = chosen.get(pair)
                if existing is None or _is_better(candidate, existing):
                    chosen[pair] = candidate
        return tuple(sorted(chosen.values(), key=lambda relationship: relationship.artifact_id))


def _initial_frontier(
    anchors: frozenset[str],
    max_hops: int,
    read_access: CriteriaReadAccess,
    entity_types: Mapping[EntityTypeName, EntityTypeInfo],
    connection_types: Mapping[ConnectionTypeName, ConnectionTypeInfo],
    checkpoint: Callable[[], None] | None,
) -> Iterable[_FrontierItem]:
    discovered: dict[str, ConnectionRecord] = {}
    pending = deque((anchor, 0) for anchor in sorted(anchors))
    visited_entities: set[str] = set()
    while pending:
        if checkpoint is not None:
            checkpoint()
        entity_id, depth = pending.popleft()
        if entity_id in visited_entities or depth >= max_hops:
            continue
        visited_entities.add(entity_id)
        for connection in read_access.find_connections_for(entity_id, direction="any"):
            if checkpoint is not None:
                checkpoint()
            discovered.setdefault(connection.artifact_id, connection)
            neighbor = connection.target if connection.source == entity_id else connection.source
            if read_access.get_entity(neighbor) is not None:
                pending.append((neighbor, depth + 1))
    for connection_id in sorted(discovered):
        if checkpoint is not None:
            checkpoint()
        relation = oriented_relation(discovered[connection_id], read_access, entity_types, connection_types)
        if relation is not None:
            yield _FrontierItem(relation, ((connection_id, "fwd"),), frozenset({connection_id}))


def _adjacent_connections(
    relation: OrientedRelation, read_access: CriteriaReadAccess, checkpoint: Callable[[], None] | None
) -> Iterable[ConnectionRecord]:
    seen: set[str] = set()
    for entity_id in (relation.source_id, relation.target_id):
        for connection in read_access.find_connections_for(entity_id, direction="any"):
            if checkpoint is not None:
                checkpoint()
            if connection.artifact_id not in seen:
                seen.add(connection.artifact_id)
                yield connection


def _derived_relation(step: DerivedStep, path: tuple[tuple[str, Literal["fwd", "rev"]], ...]) -> OrientedRelation:
    return OrientedRelation(
        f"derived:{step.connection_type.artifact_type}:{_path_key(path)}",
        step.connection_type,
        step.source_id,
        step.target_id,
        source_info=step.source_info,
        target_info=step.target_info,
        source_type=EntityTypeName(step.source_info.artifact_type) if step.source_info is not None else None,
        target_type=EntityTypeName(step.target_info.artifact_type) if step.target_info is not None else None,
        potential_steps=step.potential_steps,
    )


def _pair(key: tuple[str, str]) -> tuple[str, str]:
    first, second = sorted(key)
    return first, second


def _matches_direction(source_id: str, target_id: str, anchors: frozenset[str], direction: IncidentDirection) -> bool:
    if direction == "outgoing":
        return source_id in anchors
    if direction == "incoming":
        return target_id in anchors
    return source_id in anchors or target_id in anchors


def _is_better(candidate: DerivedRelationship, existing: DerivedRelationship) -> bool:
    if candidate.certainty != existing.certainty:
        return candidate.certainty == "certain"
    if candidate.hops != existing.hops:
        return candidate.hops < existing.hops
    return candidate.path_key < existing.path_key


def _path_key(path: tuple[tuple[str, Literal["fwd", "rev"]], ...]) -> str:
    return path_key(tuple(PathStep(connection_id, orientation) for connection_id, orientation in path))
