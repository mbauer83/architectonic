"""The facets one connection type states — read for `declaration_reader`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from src.domain.diagrams.structure._reading import severity_from
from src.domain.diagrams.structure.declaration import (
    Bridge,
    Cascade,
    Detach,
    RefuseWhileConnected,
    TargetDeletion,
)
from src.domain.diagrams.structure.facets import (
    Acyclic,
    EndMultiplicity,
    ExclusiveTarget,
    Facet,
    KindCompatibility,
    LinksOf,
    ValueForm,
)


def connection_facets(name: str, connection: Mapping[str, object]) -> tuple[Facet, ...]:
    return (
        *_acyclic(name, connection),
        *_kind_compatibility(name, connection),
        *_exclusive_target(name, connection),
        *_end_multiplicity(name, connection),
        *_value_forms(name, connection),
    )


def target_deletion_of(connection: Mapping[str, object]) -> TargetDeletion:
    """`on_target_delete`, or the boolean it generalises: `cascade_delete_source: true` is a cascade."""
    stated = connection.get("on_target_delete")
    match stated:
        case "cascade":
            return Cascade()
        case "refuse":
            return RefuseWhileConnected()
        case "detach":
            return Detach()
        case Mapping() if stated.get("bridge"):
            return Bridge(through=str(stated["bridge"]))
        case _:
            return Cascade() if connection.get("cascade_delete_source") is True else Detach()


def target_deletions(connection_types: Mapping[str, Mapping[str, object]]) -> dict[str, TargetDeletion]:
    return {name: target_deletion_of(connection) for name, connection in connection_types.items()}


def _acyclic(name: str, connection: Mapping[str, object]) -> Iterator[Facet]:
    if connection.get("acyclic") is True:
        yield Acyclic(connection=name)


def _kind_compatibility(name: str, connection: Mapping[str, object]) -> Iterator[Facet]:
    spec = connection.get("kind_compatibility")
    if not isinstance(spec, Mapping) or not spec.get("field"):
        return
    raw_pairs = spec.get("permits")
    pairs = frozenset(
        (str(pair[0]), str(pair[1]))
        for pair in (raw_pairs if isinstance(raw_pairs, list) else ())
        if isinstance(pair, list) and len(pair) == 2  # noqa: PLR2004 - a pair is two
    )
    yield KindCompatibility(
        connection=name, field=str(spec["field"]), permits=pairs, severity=severity_from(spec, "refuse"),
    )


def _exclusive_target(name: str, connection: Mapping[str, object]) -> Iterator[Facet]:
    if connection.get("exclusive_target") is True:
        yield ExclusiveTarget(connection=name)


def _end_multiplicity(name: str, connection: Mapping[str, object]) -> Iterator[Facet]:
    spec = connection.get("end_multiplicity")
    if isinstance(spec, Mapping) and spec.get("field") and isinstance(spec.get("upper_at_most"), int):
        yield EndMultiplicity(
            connection=name, field=str(spec["field"]), upper_at_most=int(str(spec["upper_at_most"])),
            severity=severity_from(spec, "refuse"),
        )


def _value_forms(name: str, connection: Mapping[str, object]) -> Iterator[Facet]:
    spec = connection.get("value_form")
    for path, grammar in (spec.items() if isinstance(spec, Mapping) else ()):
        if grammar == "multiplicity":
            yield ValueForm(subject=LinksOf(name), path=str(path), grammar="multiplicity")
