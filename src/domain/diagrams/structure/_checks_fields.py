"""The facets about a node's own fields and parts, applied to one diagram's content."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.facets import (
    FieldCardinality,
    KindCardinality,
    LinksOf,
    NodesOf,
    Parts,
    Reference,
    RequiredField,
    Undrawn,
    Unique,
    ValueForm,
)
from src.domain.diagrams.structure.findings import StructureFinding, generic_finding
from src.domain.diagrams.structure.paths import items_at, values_at
from src.domain.multiplicity import parse_multiplicity


def check_parts(content: DiagramContent, facet: Parts) -> Iterator[StructureFinding]:
    for node in content.of_kind(facet.kind):
        items = items_at(node.fields, facet.collection)
        # A gating field the node does not state is the required-field rule's finding, not this one's: refusing
        # here as well would report one gap twice, and as a contradiction where it is an omission.
        stated = facet.admitted_when is not None and node.fields.get(facet.admitted_when.field) is not None
        if items and stated and facet.admitted_when is not None and not facet.admitted_when.is_met_by(node.fields):
            yield generic_finding(
                "parts", facet.severity, "contradiction", (node.id,),
                f"{facet.kind} '{node.id}' holds {facet.collection}, which a "
                f"{facet.admitted_when.field} '{node.fields.get(facet.admitted_when.field)}' does not admit",
            )
        if facet.unique_by is not None:
            yield from _duplicates_among(node, facet, items)


def _duplicates_among(node: Node, facet: Parts, items: tuple[object, ...]) -> Iterator[StructureFinding]:
    keys = [_part_key(item, facet.unique_by) for item in items]
    repeated = sorted(key for key, count in Counter(key for key in keys if key).items() if count > 1)
    if repeated:
        yield generic_finding(
            "unique", facet.severity, "contradiction", (node.id,),
            f"{facet.kind} '{node.id}' has {facet.collection} sharing {facet.unique_by}: {', '.join(repeated)}",
        )


def _part_key(item: object, unique_by: str | None) -> str:
    """What two parts may not share: the part itself (`self`) or one of its fields."""
    if unique_by == "self":
        return str(item)
    return str(item.get(unique_by, "")) if isinstance(item, Mapping) and unique_by else ""


def check_kind_cardinality(content: DiagramContent, facet: KindCardinality) -> Iterator[StructureFinding]:
    count = len(content.of_kind(facet.kind))
    if count < facet.minimum:
        yield generic_finding(
            "kind-cardinality", "warn", "gap", (),
            f"{count} {facet.kind} on the diagram; it is drawn with at least {facet.minimum}",
        )
    if facet.maximum is not None and count > facet.maximum:
        yield generic_finding(
            "kind-cardinality", "refuse", "contradiction", tuple(node.id for node in content.of_kind(facet.kind)),
            f"{count} {facet.kind} on the diagram; it holds at most {facet.maximum}",
        )


def check_field_cardinality(content: DiagramContent, facet: FieldCardinality) -> Iterator[StructureFinding]:
    for node in content.of_kind(facet.kind):
        if facet.when is not None and not facet.when.is_met_by(node.fields):
            continue
        count = len(items_at(node.fields, facet.field))
        if count < facet.minimum:
            yield generic_finding(
                "field-cardinality", facet.severity, "gap", (node.id,),
                f"{facet.kind} '{node.id}' has {count} {facet.field}; it needs at least {facet.minimum}",
            )
        if facet.maximum is not None and count > facet.maximum:
            yield generic_finding(
                "field-cardinality", facet.severity, "contradiction", (node.id,),
                f"{facet.kind} '{node.id}' has {count} {facet.field}; it may have at most {facet.maximum}",
            )


def check_required_field(content: DiagramContent, facet: RequiredField) -> Iterator[StructureFinding]:
    for node in content.of_kind(facet.kind):
        missing = tuple(name for name in facet.fields if node.fields.get(name) is None)
        if missing:
            yield generic_finding(
                "required-field", facet.severity, "gap", (node.id,),
                f"{facet.kind} '{node.id}' does not state {', '.join(missing)}",
            )


def referable(content: DiagramContent, node: Node, facet: Reference) -> frozenset[str]:
    """What a value of `facet` on `node` may name."""
    own_parts = values_at(node.fields, f"{facet.to_own_part}[].id") if facet.to_own_part else ()
    return frozenset(
        (*(other.id for other in content.nodes if other.kind in facet.to),
         *(link.id for link in content.links if link.connection_type in facet.to_connections),
         *own_parts)
    )


def check_reference(content: DiagramContent, facet: Reference) -> Iterator[StructureFinding]:
    for node in content.of_kind(facet.kind):
        values = values_at(node.fields, facet.path)
        if facet.enforced_by is None:
            known = referable(content, node, facet)
            dangling = tuple(value for value in values if value not in known)
            if dangling:
                yield generic_finding(
                    "reference", facet.severity, "contradiction", (node.id,),
                    f"{facet.kind} '{node.id}': {facet.path} names what is not there: {', '.join(dangling)}",
                )
        yield from _reference_count(node, facet, len(values))


def _reference_count(node: Node, facet: Reference, count: int) -> Iterator[StructureFinding]:
    exactly_one = facet.exactly_one_when is not None and facet.exactly_one_when.is_met_by(node.fields)
    if count < facet.minimum:
        yield generic_finding(
            "reference", facet.severity, "gap", (node.id,),
            f"{facet.kind} '{node.id}' names {count} in {facet.path}; it needs at least {facet.minimum}",
        )
    if (facet.maximum is not None and count > facet.maximum) or (exactly_one and count > 1):
        yield generic_finding(
            "reference", facet.severity, "contradiction", (node.id,),
            f"{facet.kind} '{node.id}' names {count} in {facet.path}; it may name "
            f"{1 if exactly_one else facet.maximum}",
        )


def check_value_form(content: DiagramContent, facet: ValueForm) -> Iterator[StructureFinding]:
    stated: tuple[tuple[str, Mapping[str, object]], ...]
    match facet.subject:
        case NodesOf(kind=kind):
            stated = tuple((node.id, node.fields) for node in content.of_kind(kind))
        case LinksOf(connection=connection):
            stated = tuple((link.id, link.fields) for link in content.links if link.connection_type == connection)
    for subject, fields in stated:
        malformed = tuple(value for value in values_at(fields, facet.path) if parse_multiplicity(value) is None)
        if malformed:
            yield generic_finding(
                "value-form", facet.severity, "contradiction", (subject,),
                f"'{subject}': {facet.path} {', '.join(malformed)} is not a {facet.grammar} (n, n..m, n..* or *)",
            )


def check_unique(content: DiagramContent, facet: Unique) -> Iterator[StructureFinding]:
    if facet.enforced_by is not None or facet.scope == "workspace":
        return
    nodes = content.of_kind(facet.kind)
    if facet.collection is not None:
        for node in nodes:
            parts = Parts(facet.kind, facet.collection, None, facet.field, facet.severity)
            yield from _duplicates_among(node, parts, items_at(node.fields, facet.collection))
        return
    holders: dict[str, list[str]] = {}
    for node in nodes:
        value = content.bindings.get(node.id) if facet.field == "binding" else node.fields.get(facet.field)
        if isinstance(value, str) and value:
            holders.setdefault(value, []).append(node.id)
    for value, ids in holders.items():
        if len(ids) > 1:
            yield generic_finding(
                "unique", facet.severity, "contradiction", tuple(ids),
                f"{len(ids)} {facet.kind} share the {facet.field} '{value}'",
            )


def _states_undrawn(fields: Mapping[str, object], facet: Undrawn) -> bool:
    """Whether a record states what `facet` holds back: anything, a field at all, or one of its values."""
    if facet.field is None:
        return True
    value = fields.get(facet.field)
    if not facet.values:
        return value not in (None, False, "", [])
    return str(value).lower() in facet.values


def check_undrawn(content: DiagramContent, facet: Undrawn) -> Iterator[StructureFinding]:
    stated: tuple[tuple[str, Mapping[str, object]], ...]
    match facet.subject:
        case NodesOf(kind=kind):
            stated = tuple((node.id, node.fields) for node in content.of_kind(kind))
        case LinksOf(connection=connection):
            stated = tuple((link.id, link.fields) for link in content.links if link.connection_type == connection)
    for subject, fields in stated:
        if _states_undrawn(fields, facet):
            yield generic_finding(
                "undrawn", facet.severity, "contradiction", (subject,),
                f"'{subject}' is declared but this diagram type does not draw it yet",
            )
