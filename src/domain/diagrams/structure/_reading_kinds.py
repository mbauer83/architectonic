"""The facets one entity type states about its own nodes — read for `declaration_reader`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from src.domain.diagrams.structure._reading import (
    condition_from,
    condition_of,
    counted_from,
    entries,
    expand_kinds,
    names_from,
    severity_from,
)
from src.domain.diagrams.structure.declaration import NodeDeletion
from src.domain.diagrams.structure.facets import (
    Axis,
    Facet,
    FieldCardinality,
    KindCardinality,
    NodesOf,
    OccurrenceOrder,
    Ordering,
    PairedMarkers,
    Parts,
    Reference,
    ReferenceDeletion,
    RequiredField,
    Span,
    Unique,
    ValueForm,
)


def kind_facets(
    kind: str, entity: Mapping[str, object], class_members: Mapping[str, tuple[str, ...]],
) -> tuple[Facet, ...]:
    return (
        *_cardinality(kind, entity),
        *_required_fields(kind, entity),
        *_parts(kind, entity),
        *_ordering(kind, entity),
        *_unique(kind, entity),
        *_span(kind, entity),
        *_field_cardinality(kind, entity),
        *_references(kind, entity, class_members),
        *_occurrence_order(kind, entity),
        *_paired_markers(kind, entity),
        *_value_forms(kind, entity),
    )


def node_deletions(entity_types: Mapping[str, Mapping[str, object]]) -> dict[str, NodeDeletion]:
    return {
        kind: "refuse-while-holding"
        for kind, entity in entity_types.items()
        if entity.get("on_delete") == "refuse-while-holding"
    }


def _cardinality(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    minimum, maximum = entity.get("min"), entity.get("max")
    if (isinstance(minimum, int) and minimum > 0) or isinstance(maximum, int):
        yield KindCardinality(
            kind=kind, minimum=minimum if isinstance(minimum, int) else 0,
            maximum=maximum if isinstance(maximum, int) else None,
        )


def _required_fields(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    properties = entity.get("properties")
    if not isinstance(properties, Mapping):
        return
    required = tuple(
        str(name) for name, spec in properties.items()
        if isinstance(spec, Mapping) and spec.get("required", False) is True
    )
    if required:
        yield RequiredField(kind=kind, fields=required)


def _parts(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    parts = entity.get("parts")
    if not isinstance(parts, Mapping):
        return
    for collection, spec in parts.items():
        if not isinstance(spec, Mapping):
            continue
        unique_by = spec.get("unique_by")
        yield Parts(
            kind=kind, collection=str(collection), admitted_when=condition_from(spec.get("admitted_when")),
            unique_by=str(unique_by) if unique_by else None, severity=severity_from(spec, "refuse"),
        )
        if spec.get("ordered") is True:
            yield Ordering(kind=kind, axis="y", collection=str(collection))


def _axis(raw: object) -> Axis | None:
    match raw:
        case "x":
            return "x"
        case "y":
            return "y"
        case "flow":
            return "flow"
        case _:
            return None


def _ordering(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    ordering = entity.get("ordering")
    if isinstance(ordering, Mapping) and (axis := _axis(ordering.get("axis"))) is not None:
        yield Ordering(kind=kind, axis=axis, temporal=ordering.get("temporal") is True)


def _unique(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    raw = entity.get("unique")
    for item in raw if isinstance(raw, list) else ():
        spec: Mapping[str, object] = {"field": item} if isinstance(item, str) else item
        if not isinstance(spec, Mapping) or not spec.get("field"):
            continue
        within = spec.get("within")
        yield Unique(
            kind=kind, field=str(spec["field"]),
            scope="workspace" if spec.get("scope") == "workspace" else "diagram",
            collection=str(within) if within else None,
            enforced_by=str(spec["enforced_by"]) if spec.get("enforced_by") else None,
            severity=severity_from(spec, "warn"),
        )


def _span(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    span = entity.get("span")
    if not isinstance(span, Mapping) or not all(span.get(key) for key in ("start", "end", "over")):
        return
    operands = span.get("operands")
    yield Span(
        kind=kind, operands=str(operands) if operands else None, start=str(span["start"]),
        end=str(span["end"]), over=str(span["over"]),
        nesting="disjoint" if span.get("nesting") == "disjoint" else "nested-or-disjoint",
        severity=severity_from(span, "refuse"),
    )


def _field_cardinality(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    for spec in entries(entity.get("field_cardinality")):
        if not spec.get("field"):
            continue
        minimum, maximum = counted_from(spec)
        yield FieldCardinality(
            kind=kind, field=str(spec["field"]), when=condition_of(spec), minimum=minimum, maximum=maximum,
            severity=severity_from(spec, "refuse"),
        )


def _reference_deletion(raw: object) -> ReferenceDeletion:
    match raw:
        case "reanchor-previous":
            return "reanchor-previous"
        case "ask":
            return "ask"
        case _:
            return "remove-value"


def _references(
    kind: str, entity: Mapping[str, object], class_members: Mapping[str, tuple[str, ...]],
) -> Iterator[Facet]:
    for spec in entries(entity.get("references")):
        if not spec.get("path"):
            continue
        minimum, maximum = counted_from(spec)
        own_part = spec.get("to_own_part")
        yield Reference(
            kind=kind, path=str(spec["path"]),
            to=expand_kinds(names_from(spec.get("to")), class_members),
            to_connections=names_from(spec.get("to_connections")),
            to_own_part=str(own_part) if own_part else None,
            minimum=minimum, maximum=maximum,
            exactly_one_when=condition_of(_mapping(spec.get("exactly_one"))),
            on_target_delete=_reference_deletion(spec.get("on_target_delete")),
            enforced_by=str(spec["enforced_by"]) if spec.get("enforced_by") else None,
            severity=severity_from(spec, "refuse"),
        )


def _occurrence_order(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    for spec in entries(entity.get("occurrence_order")):
        when = condition_of(spec)
        position = spec.get("position")
        if when is None or not spec.get("end") or position not in ("first", "last"):
            continue
        yield OccurrenceOrder(
            kind=kind, when=when, end=str(spec["end"]), position="first" if position == "first" else "last",
            once=spec.get("once") is True, severity=severity_from(spec, "refuse"),
        )


def _paired_markers(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    markers = entity.get("paired_markers")
    if not isinstance(markers, Mapping):
        return
    opening, closing = markers.get("open"), markers.get("close")
    if not (isinstance(opening, Mapping) and isinstance(closing, Mapping)):
        return
    # `end`, not `on`: YAML 1.1 reads a bare `on` key as the boolean true.
    if not all(side.get(key) for side in (opening, closing) for key in ("field", "end")):
        return
    yield PairedMarkers(
        kind=kind, open_field=str(opening["field"]), open_end=str(opening["end"]),
        close_field=str(closing["field"]), close_end=str(closing["end"]), severity=severity_from(markers, "refuse"),
    )


def _value_forms(kind: str, entity: Mapping[str, object]) -> Iterator[Facet]:
    spec = entity.get("value_form")
    for path, grammar in (spec.items() if isinstance(spec, Mapping) else ()):
        if grammar == "multiplicity":
            yield ValueForm(subject=NodesOf(kind), path=str(path), grammar="multiplicity")


def _mapping(raw: object) -> Mapping[str, object]:
    return raw if isinstance(raw, Mapping) else {}
