"""The one reading of the structure a diagram type declares in its `ontology.yaml`.

Called by the ontology loader, which owns the file. Two kinds of key are read here:

* the fields the ontology has always carried — an entity type's `min`/`max` and its
  `required_connections`, a connection type's `cascade_delete_source` and `exclusive_target`, the
  `permitted_relationships` table, the properties marked `required` — which become facets *as they
  are*, so no rule is stated twice;
* the keys that complete them: `connection_bounds` (the generalisation of `required_connections`,
  accepted beside it), `parts`, `ordering`, `unique`, `span`, `field_cardinality`, `references`,
  `occurrence_order`, `paired_markers`, `on_delete` on an entity type; `on_target_delete`,
  `acyclic`, `kind_compatibility`, `end_multiplicity`, `value_form` on a connection type; and a
  top-level `structure:` block for what belongs to no one kind — `arrangement`, `entry`,
  `module_rules`, `undrawn`, and `content` where a projection decides canvas membership.

A type states its structure by having a `structure:` block. Without one it declares none, and none
is enforced: a type opts in whole, not one key at a time.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure._reading import (
    cardinality_from,
    condition_of,
    entries,
    expand_kinds,
    names_from,
    severity_from,
)
from src.domain.diagrams.structure._reading_connections import connection_facets, target_deletions
from src.domain.diagrams.structure._reading_kinds import kind_facets, node_deletions
from src.domain.diagrams.structure._reading_structure import arrangement_from, structure_block_facets
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import (
    EndBound,
    EndRole,
    Facet,
    PermittedEnd,
)
from src.domain.ontology_representation.ontology_types import RequiredConnection
from src.domain.relationships.permitted_relationships import PermittedRelationshipSet

STRUCTURE_KEY = "structure"
_LEGACY_BOUNDS_KEY = "required_connections"
_BOUNDS_KEY = "connection_bounds"


@dataclass(frozen=True)
class _BoundEntry:
    connection: str
    named_target: str | None
    direction: str
    cardinality: tuple[int, int | None]
    role: str | None
    entry: Mapping[str, object]


def _bound_entries(entity: Mapping[str, object]) -> tuple[_BoundEntry, ...]:
    legacy = tuple(
        _BoundEntry(
            connection=str(raw["connection_type"]),
            named_target=str(raw["target"]) if raw.get("target") else None,
            direction="out",
            cardinality=cardinality_from(raw.get("cardinality")),
            role=None,
            entry=raw,
        )
        for raw in entries(entity.get(_LEGACY_BOUNDS_KEY))
        if raw.get("connection_type")
    )
    current = tuple(
        _BoundEntry(
            connection=str(raw["connection"]),
            named_target=str(raw["to"]) if raw.get("to") else None,
            direction="in" if raw.get("direction") == "in" else "out",
            cardinality=cardinality_from(raw.get("cardinality")),
            role=str(raw["role"]) if raw.get("role") else None,
            entry=raw,
        )
        for raw in entries(entity.get(_BOUNDS_KEY))
        if raw.get("connection")
    )
    return legacy + current


def required_connections_of(entity: Mapping[str, object]) -> tuple[RequiredConnection, ...]:
    """The bounds an entity type states that oblige it to connect out — the form guidance serves.

    Read from both keys, by the same reading the structure uses, so the served list and the enforced
    bounds cannot disagree. The config parser reads a merged entry through this too.
    """
    return tuple(
        RequiredConnection(
            connection_type=bound.connection,
            target=bound.named_target,
            cardinality_min=bound.cardinality[0],
            cardinality_max=bound.cardinality[1],
        )
        for bound in _bound_entries(entity)
        if bound.direction == "out" and bound.cardinality[0] >= 1 and bound.named_target is not None
    )


def _role(raw: str | None) -> EndRole | None:
    match raw:
        case "placement":
            return "placement"
        case "span":
            return "span"
        case _:
            return None


def end_bounds_of(
    kind: str, entity: Mapping[str, object], class_members: Mapping[str, tuple[str, ...]],
) -> tuple[EndBound, ...]:
    return tuple(
        EndBound(
            kind=kind,
            connection=bound.connection,
            direction="in" if bound.direction == "in" else "out",
            ends=expand_kinds(names_from(bound.named_target), class_members) if bound.named_target else (),
            minimum=bound.cardinality[0],
            maximum=bound.cardinality[1],
            role=_role(bound.role),
            when=condition_of(bound.entry),
            severity=severity_from(bound.entry, "refuse"),
        )
        for bound in _bound_entries(entity)
    )


def _permitted_ends(
    permitted: PermittedRelationshipSet, kinds: frozenset[str], connections: frozenset[str],
) -> tuple[PermittedEnd, ...]:
    """The permitted table, restricted to what joins two of the type's own kinds by its own connections."""
    pairs: dict[str, set[tuple[str, str]]] = {}
    for rule in permitted.rules():
        if rule.connection_type in connections and rule.source_type in kinds and rule.target_type in kinds:
            pairs.setdefault(str(rule.connection_type), set()).add((str(rule.source_type), str(rule.target_type)))
    return tuple(PermittedEnd(connection=name, pairs=frozenset(found)) for name, found in sorted(pairs.items()))


def structure_declaration_from_config(
    raw: Mapping[str, object],
    class_members: Mapping[str, tuple[str, ...]],
    permitted: PermittedRelationshipSet,
) -> StructureDeclaration:
    """Every facet the ontology mapping `raw` states, or an empty declaration for a type with none."""
    structure = raw.get(STRUCTURE_KEY)
    if not isinstance(structure, Mapping):
        return StructureDeclaration.empty()
    entity_types = _mapping(raw.get("entity_types"))
    connection_types = _mapping(raw.get("connection_types"))
    kinds = frozenset(entity_types)
    connections = frozenset(connection_types)
    facets: tuple[Facet, ...] = (
        *(
            facet
            for kind, entity in entity_types.items()
            for facet in (*end_bounds_of(kind, entity, class_members), *kind_facets(kind, entity, class_members))
        ),
        *_permitted_ends(permitted, kinds, connections),
        *(facet for name, conn in connection_types.items() for facet in connection_facets(name, conn)),
        *structure_block_facets(structure, class_members),
    )
    return StructureDeclaration(
        facets=facets,
        arrangement=arrangement_from(structure.get("arrangement")),
        on_target_delete=target_deletions(connection_types),
        on_delete=node_deletions(entity_types),
        connection_types=connections,
        kinds=kinds,
        content_is_projected=structure.get("content") == "projected",
    )


def _mapping(raw: object) -> dict[str, Mapping[str, object]]:
    if not isinstance(raw, Mapping):
        return {}
    return {str(name): (value if isinstance(value, Mapping) else {}) for name, value in raw.items()}
