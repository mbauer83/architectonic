"""The top-level `structure:` block — what belongs to no single kind — read for `declaration_reader`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from src.domain.diagrams.structure._reading import entries, expand_kinds, names_from, severity_from
from src.domain.diagrams.structure.declaration import Arrangement, BandedFlow, Free, Ordinal
from src.domain.diagrams.structure.facets import (
    Entry,
    Facet,
    LinksOf,
    ModuleRule,
    ModuleRuleSeverity,
    NodesOf,
    Subject,
    Undrawn,
)


def arrangement_from(raw: object) -> Arrangement | None:
    if not isinstance(raw, Mapping):
        return None
    match raw.get("kind"):
        case "free":
            return Free()
        case "ordinal":
            axes = raw.get("axes")
            return Ordinal(axes={str(k): str(v) for k, v in axes.items()} if isinstance(axes, Mapping) else {})
        case "banded-flow" if raw.get("band"):
            return BandedFlow(band=str(raw["band"]))
        case _:
            return None


def structure_block_facets(
    structure: Mapping[str, object], class_members: Mapping[str, tuple[str, ...]],
) -> tuple[Facet, ...]:
    return (*_entry(structure, class_members), *_module_rules(structure), *_undrawn(structure))


def _entry(structure: Mapping[str, object], class_members: Mapping[str, tuple[str, ...]]) -> Iterator[Facet]:
    entry = structure.get("entry")
    if isinstance(entry, Mapping) and entry.get("over") and entry.get("through"):
        yield Entry(
            over=expand_kinds(names_from(entry["over"]), class_members),
            through=names_from(entry["through"]),
            severity=severity_from(entry, "warn"),
        )


def _module_severity(raw: object) -> ModuleRuleSeverity:
    match raw:
        case "refuse":
            return "refuse"
        case "advise":
            return "advise"
        case _:
            return "warn"


def _module_rules(structure: Mapping[str, object]) -> Iterator[Facet]:
    for rule in entries(structure.get("module_rules")):
        if rule.get("code"):
            yield ModuleRule(code=str(rule["code"]), severity=_module_severity(rule.get("severity")))


def _subject(spec: Mapping[str, object]) -> Subject | None:
    if spec.get("kind"):
        return NodesOf(str(spec["kind"]))
    if spec.get("connection"):
        return LinksOf(str(spec["connection"]))
    return None


def _undrawn(structure: Mapping[str, object]) -> Iterator[Facet]:
    for spec in entries(structure.get("undrawn")):
        subject = _subject(spec)
        if subject is None:
            continue
        values = frozenset(str(value).lower() for value in names_from(spec.get("values")))
        fields = names_from(spec.get("fields")) or names_from(spec.get("field"))
        if not fields:
            yield Undrawn(subject=subject)
        for field in fields:
            yield Undrawn(subject=subject, field=field, values=values)
