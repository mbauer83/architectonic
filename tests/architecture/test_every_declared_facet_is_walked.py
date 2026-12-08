"""Every facet every diagram type declares is walked: a content it holds on, and the change it refuses.

The conformance suite of plan §3.4 (C.1), at the domain layer; REST, MCP and the canvas evaluator
join it in stages 2 and 3. It is driven by the declarations, not by a list of rules: for each facet a
type's ontology states, a generator builds the smallest content that satisfies the type (from the
declaration's own prerequisites) and the smallest command that breaks the facet, and asserts the
facet's code — refused by the command where the facet refuses, reported as a finding where it warns.
A facet kind with no generator fails here, so a new kind of rule cannot ship unwalked.

The second test is the guard the reader needed: every structure key a type's ontology spells must
yield a facet. YAML 1.1 read a bare `on:` key as the boolean true and a declared rule silently
loaded as nothing; the declaration looked complete and enforced less.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import cache
from itertools import count
from pathlib import Path

import pytest

from src.domain.diagrams.structure.commands import ConnectParts, CreatePart, CreateSubpart, EndLink, PartCommand
from src.domain.diagrams.structure.content import DiagramContent, Link, Node, diagram_content
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.facets import (
    Acyclic,
    EndBound,
    EndMultiplicity,
    Entry,
    ExclusiveTarget,
    Facet,
    FieldCardinality,
    KindCardinality,
    KindCompatibility,
    LinksOf,
    ModuleRule,
    NodesOf,
    OccurrenceOrder,
    Ordering,
    PairedMarkers,
    Parts,
    PermittedEnd,
    Reference,
    RequiredField,
    Span,
    Undrawn,
    Unique,
    ValueForm,
)
from src.domain.diagrams.structure.findings import STRUCTURE_CODES
from src.domain.diagrams.structure.part_commands import Applied, apply_command
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.app_bootstrap import build_module_registry

_DIAGRAM_TYPES = Path(__file__).resolve().parents[2] / "src" / "diagram_types"


def _structured_modules() -> list[DiagramTypeModule]:
    registry = build_module_registry(complete_vocabulary=True)
    return [m for m in registry.all_diagram_types().values() if not m.structure.is_empty()]


def _facets() -> list[tuple[DiagramTypeModule, Facet]]:
    return [(module, facet) for module in _structured_modules() for facet in module.structure.facets]


@dataclass
class _Builder:
    """Builds content the declaration accepts, one command at a time, creating prerequisites first."""

    declaration: StructureDeclaration
    content: DiagramContent
    ids: Iterator[int]

    def fresh(self, prefix: str) -> str:
        return f"{prefix}{next(self.ids)}"

    def apply(self, command: PartCommand) -> None:
        outcome = apply_command(self.content, self.declaration, command)
        assert isinstance(outcome, Applied), (command, outcome)
        self.content = outcome.content

    def node(self, kind: str, fields: dict[str, object] | None = None, skip: EndBound | None = None) -> str:
        stated = dict(fields or {})
        ends: list[EndLink] = []
        for bound in self.declaration.end_bounds_of(kind):
            applies = bound != skip and (bound.when is None or bound.when.is_met_by(stated))
            if not applies or bound.direction != "out" or bound.minimum < 1 or not bound.ends:
                continue
            for _ in range(bound.minimum):
                far = self._existing_or_new(bound.ends[0], exclude=[end.far for end in ends])
                ends.append(EndLink(bound.connection, far, self.fresh("l")))
        node_id = self.fresh(kind[:3])
        self.apply(CreatePart(node_id, kind, stated, tuple(ends)))
        return node_id

    def _existing_or_new(self, kind: str, exclude: list[str]) -> str:
        existing = [node.id for node in self.content.of_kind(kind) if node.id not in exclude]
        return existing[0] if existing else self.node(kind)


def _drawn(module: DiagramTypeModule) -> StructureDeclaration:
    """The declaration as it will read once every held-back construct is drawn: a rule on a construct
    the renderer cannot draw yet still has to hold, and is walked as if it could be stored."""
    # This walk isolates the content facets. Projected types' command boundary is walked separately.
    return replace(
        module.structure, facets=tuple(f for f in module.structure.facets if not isinstance(f, Undrawn)),
        content_is_projected=False,
    )


def _builder(module: DiagramTypeModule) -> _Builder:
    return _Builder(_drawn(module), DiagramContent(), count())


def _refused_with(
    module: DiagramTypeModule, builder: _Builder, command: PartCommand, code: str, *, a_gap: bool = False,
) -> None:
    """`command` introduces `code`; it is refused unless the finding is a gap a later command may fill."""
    declaration = _drawn(module)
    before = findings(builder.content, declaration)
    outcome = apply_command(builder.content, declaration, command)
    after_content = outcome.content if isinstance(outcome, Applied) else _forced(builder.content, command, module)
    introduced = {f.code for f in findings(after_content, declaration)} - {f.code for f in before}
    assert code in introduced or (not isinstance(outcome, Applied) and outcome.code == code), (command, outcome)
    assert a_gap or code.startswith("W") or not isinstance(outcome, Applied), (command, "was accepted")


def _forced(content: DiagramContent, command: PartCommand, module: DiagramTypeModule) -> DiagramContent:
    """The content the command would make, rules aside — to read which findings it introduces."""
    shapes = tuple(Parts(p.kind, p.collection, None, None) for p in module.structure.of_type(Parts))
    permissive = StructureDeclaration(
        facets=shapes, kinds=module.structure.kinds, connection_types=module.structure.connection_types,
    )
    outcome = apply_command(content, permissive, command)
    assert isinstance(outcome, Applied), outcome
    return outcome.content


def _pair(builder: _Builder, kinds: frozenset[tuple[str, str]]) -> tuple[str, str]:
    source_kind, target_kind = sorted(kinds)[0]
    return builder.node(source_kind), builder.node(target_kind)


def _walk_end_bound(module: DiagramTypeModule, facet: EndBound) -> None:
    builder = _builder(module)
    code = STRUCTURE_CODES["placement" if facet.role == "placement" else "end-bound"]
    fields = {facet.when.field: sorted(facet.when.values)[0]} if facet.when and facet.when.holds == "in" else {}
    far_kind = _far_kind(module, facet)
    if facet.maximum is not None and facet.direction == "out":
        node = builder.node(facet.kind, fields)
        for _ in range(facet.maximum + 1 - len(builder.content.links_from(node, facet.connection))):
            far = builder.node(far_kind)
            command = ConnectParts(builder.fresh("x"), facet.connection, node, far)
            if len(builder.content.links_from(node, facet.connection)) < facet.maximum:
                builder.apply(command)
                continue
            _refused_with(module, builder, command, code.refusal)
        return
    if facet.role == "placement":
        _refused_with(module, builder, CreatePart(builder.fresh("n"), facet.kind, fields), code.refusal)
        return
    if facet.minimum == 0:
        node, far = builder.node(facet.kind, fields), builder.node(far_kind)
        builder.apply(ConnectParts(builder.fresh("x"), facet.connection, node, far))
        return
    before = findings(builder.content, _drawn(module))
    builder.node(facet.kind, fields, skip=facet)
    introduced = {f.code for f in findings(builder.content, _drawn(module))} - {f.code for f in before}
    assert code.refusal in introduced, facet


def _far_kind(module: DiagramTypeModule, facet: EndBound) -> str:
    """What the bound's connection reaches from its kind: its stated ends, else what the table permits."""
    if facet.ends:
        return facet.ends[0]
    permitted = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == facet.connection)
    return sorted(target for source, target in permitted if source == facet.kind)[0]


def _walk_permitted_end(module: DiagramTypeModule, facet: PermittedEnd) -> None:
    source_kind, target_kind = min(facet.pairs)
    permitted = DiagramContent(
        nodes=(Node("source", source_kind, {}), Node("target", target_kind, {})),
        links=(Link("allowed", facet.connection, "source", "target"),),
    )
    assert all(finding.rule != "permitted-end" for finding in findings(permitted, _drawn(module)))
    outside = sorted({(s, t) for s in module.structure.kinds for t in module.structure.kinds} - facet.pairs)
    if not outside:
        return  # This facet permits all pairs of declared kinds.
    builder = _builder(module)
    source, target = builder.node(outside[0][0]), builder.node(outside[0][1])
    _refused_with(module, builder, ConnectParts("x", facet.connection, source, target),
                  STRUCTURE_CODES["permitted-end"].refusal)


def _walk_parts(module: DiagramTypeModule, facet: Parts) -> None:
    builder = _builder(module)
    gate = facet.admitted_when
    owner = builder.node(facet.kind, {gate.field: "not-admitted"} if gate else {})
    item: object = "x" if facet.unique_by == "self" else {"id": "p1", "name": "x"}
    _refused_with(module, builder, CreateSubpart(owner, facet.collection, item), STRUCTURE_CODES["parts"].refusal)


def _walk_kind_cardinality(module: DiagramTypeModule, facet: KindCardinality) -> None:
    assert facet.minimum > 0
    found = {f.code for f in findings(DiagramContent(), _drawn(module))}
    assert STRUCTURE_CODES["kind-cardinality"].warning in found


def _walk_field_cardinality(module: DiagramTypeModule, facet: FieldCardinality) -> None:
    builder = _builder(module)
    fields = {facet.when.field: sorted(facet.when.values)[0]} if facet.when else {}
    command = CreatePart(builder.fresh("n"), facet.kind, {**fields, facet.field: []})
    code = STRUCTURE_CODES["field-cardinality"].refusal
    if facet.minimum > 0:
        _refused_with(module, builder, command, code, a_gap=True)
    if facet.maximum is not None:
        _refused_with(module, builder, CreatePart(builder.fresh("n"), facet.kind,
                                                  {**fields, facet.field: [{}] * (facet.maximum + 1)}), code)


def _walk_required_field(module: DiagramTypeModule, facet: RequiredField) -> None:
    content = diagram_content({facet.kind: [{"id": "n"}]}, [])
    assert STRUCTURE_CODES["required-field"].warning in {f.code for f in findings(content, _drawn(module))}


def _walk_ordering(module: DiagramTypeModule, facet: Ordering) -> None:
    assert facet.kind in module.structure.kinds and facet.axis in ("x", "y", "flow")


def _walk_span(module: DiagramTypeModule, facet: Span) -> None:
    builder = _builder(module)
    bounds = {facet.start: "missing", facet.end: "missing"}
    fields = {facet.operands: [bounds]} if facet.operands else bounds
    _refused_with(module, builder, CreatePart("s", facet.kind, fields), STRUCTURE_CODES["span"].refusal)


def _walk_reference(module: DiagramTypeModule, facet: Reference) -> None:
    if facet.enforced_by is not None:
        codes = {code for c in module.diagram_verification_contributions() for code in c.diagnostic_codes}
        assert facet.enforced_by in codes, (facet, "names a rule no contribution of its module reports")
        return
    builder = _builder(module)
    key = facet.path.split(".")[0].removesuffix("[]")
    command = CreatePart(builder.fresh("n"), facet.kind, {key: ["missing"] if "ids" in key else "missing"})
    _refused_with(module, builder, command, STRUCTURE_CODES["reference"].refusal)


def _walk_occurrence_order(module: DiagramTypeModule, facet: OccurrenceOrder) -> None:
    builder = _builder(module)
    marked = {facet.when.field: sorted(facet.when.values)[0]}
    first = builder.node(facet.kind, {} if facet.position == "first" else marked)
    second = CreatePart(builder.fresh("n"), facet.kind, {} if facet.position == "last" else marked,
                        _ends_like(builder, first))
    _refused_with(module, builder, second, STRUCTURE_CODES["occurrence-order"].refusal)


def _ends_like(builder: _Builder, node: str) -> tuple[EndLink, ...]:
    return tuple(EndLink(link.connection_type, link.target, builder.fresh("l"))
                 for link in builder.content.links_from(node))


def _walk_paired_markers(module: DiagramTypeModule, facet: PairedMarkers) -> None:
    builder = _builder(module)
    template = builder.node(facet.kind)
    closing = CreatePart(builder.fresh("n"), facet.kind, {facet.close_field: True}, _ends_like(builder, template))
    _refused_with(module, builder, closing, STRUCTURE_CODES["paired-markers"].refusal)


def _walk_acyclic(module: DiagramTypeModule, facet: Acyclic) -> None:
    builder = _builder(module)
    pairs = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == facet.connection)
    kind = next(s for s, t in sorted(pairs) if s == t)
    node = builder.node(kind)
    _refused_with(module, builder, ConnectParts("x", facet.connection, node, node), STRUCTURE_CODES["acyclic"].refusal)


def _walk_kind_compatibility(module: DiagramTypeModule, facet: KindCompatibility) -> None:
    builder = _builder(module)
    pairs = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == facet.connection)
    source_kind, target_kind = sorted(pairs)[0]
    source = builder.node(source_kind, {facet.field: "incompatible-a"})
    target = builder.node(target_kind, {facet.field: "incompatible-b"})
    _refused_with(module, builder, ConnectParts("x", facet.connection, source, target),
                  STRUCTURE_CODES["kind-compatibility"].refusal)


def _walk_exclusive_target(module: DiagramTypeModule, facet: ExclusiveTarget) -> None:
    builder = _builder(module)
    pairs = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == facet.connection)
    first, target = _pair(builder, pairs)
    builder.apply(ConnectParts("x1", facet.connection, first, target))
    second = builder.node(sorted(pairs)[0][0])
    _refused_with(module, builder, ConnectParts("x2", facet.connection, second, target),
                  STRUCTURE_CODES["exclusive-target"].refusal)


def _walk_end_multiplicity(module: DiagramTypeModule, facet: EndMultiplicity) -> None:
    builder = _builder(module)
    pairs = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == facet.connection)
    source, target = _pair(builder, pairs)
    command = ConnectParts("x", facet.connection, source, target, {facet.field: "*"})
    _refused_with(module, builder, command, STRUCTURE_CODES["end-multiplicity"].refusal)


def _walk_value_form(module: DiagramTypeModule, facet: ValueForm) -> None:
    builder = _builder(module)
    code = STRUCTURE_CODES["value-form"].refusal
    match facet.subject:
        case LinksOf(connection=connection):
            pairs = next(p.pairs for p in module.structure.of_type(PermittedEnd) if p.connection == connection)
            source, target = _pair(builder, pairs)
            _refused_with(module, builder, ConnectParts("x", connection, source, target, {facet.path: "3..1"}), code)
        case NodesOf(kind=kind):
            collection, field = facet.path.split("[].")
            admitted = next((p.admitted_when for p in module.structure.of_type(Parts)
                             if p.kind == kind and p.collection == collection), None)
            fields = {admitted.field: sorted(admitted.values)[0]} if admitted else {}
            node = builder.node(kind, fields)
            _refused_with(module, builder, CreateSubpart(node, collection, {"id": "p", "name": "p", field: "3..1"}),
                          code)


def _walk_unique(module: DiagramTypeModule, facet: Unique) -> None:
    if facet.enforced_by is not None:
        codes = {code for c in module.diagram_verification_contributions() for code in c.diagnostic_codes}
        assert facet.enforced_by in codes, facet
        return
    bindings = [{"id": f"b{i}", "subject": {"kind": "entity", "id": f"n{i}"}, "correspondence_kind": "represents",
                 "target": {"entity_id": "X"}} for i in (1, 2)]
    same = {"label": "same"} if facet.field != "binding" else {}
    content = diagram_content({facet.kind: [{"id": "n1", **same}, {"id": "n2", **same}]}, [], bindings)
    assert STRUCTURE_CODES["unique"].warning in {f.code for f in findings(content, _drawn(module))}


def _walk_entry(module: DiagramTypeModule, facet: Entry) -> None:
    builder = _builder(module)
    builder.node(facet.over[0])
    builder.node(facet.over[0])
    assert STRUCTURE_CODES["entry"].warning in {f.code for f in findings(builder.content, _drawn(module))}


def _walk_undrawn(module: DiagramTypeModule, facet: Undrawn) -> None:
    content = DiagramContent()
    code = STRUCTURE_CODES["undrawn"].refusal
    stated = {facet.field: sorted(facet.values)[0] if facet.values else "x"} if facet.field else {}
    match facet.subject:
        case NodesOf(kind=kind):
            content = diagram_content({kind: [{"id": "n", **stated}]}, [])
        case LinksOf(connection=connection):
            link = {"id": "c", "conn_type": connection, "source": "a", "target": "b", **stated}
            content = diagram_content({}, [link])
    assert code in {f.code for f in findings(content, module.structure)}


def _walk_module_rule(module: DiagramTypeModule, facet: ModuleRule) -> None:
    contributed = {code for c in module.diagram_verification_contributions() for code in c.diagnostic_codes}
    assert facet.code in module.structure_checks() or facet.code in contributed, facet


_WALKS: dict[type, Callable[[DiagramTypeModule, Facet], None]] = {
    EndBound: _walk_end_bound, PermittedEnd: _walk_permitted_end, Parts: _walk_parts,
    KindCardinality: _walk_kind_cardinality, FieldCardinality: _walk_field_cardinality,
    RequiredField: _walk_required_field, Ordering: _walk_ordering, Span: _walk_span, Reference: _walk_reference,
    OccurrenceOrder: _walk_occurrence_order, PairedMarkers: _walk_paired_markers, Acyclic: _walk_acyclic,
    KindCompatibility: _walk_kind_compatibility, ExclusiveTarget: _walk_exclusive_target,
    EndMultiplicity: _walk_end_multiplicity, ValueForm: _walk_value_form, Unique: _walk_unique,
    Entry: _walk_entry, Undrawn: _walk_undrawn, ModuleRule: _walk_module_rule,
}


def test_every_kind_of_facet_has_a_walk() -> None:
    from typing import get_args  # noqa: PLC0415

    from src.domain.diagrams.structure import facets  # noqa: PLC0415

    assert set(get_args(facets.Facet.__value__)) == set(_WALKS)


@pytest.mark.parametrize(
    ("module", "facet"), _facets(), ids=lambda value: getattr(value, "name", None) or type(value).__name__,
)
def test_a_declared_facet_holds_on_content_and_refuses_its_breach(module: DiagramTypeModule, facet: Facet) -> None:
    _WALKS[type(facet)](module, facet)


_STRUCTURE_KEYS_ON_KINDS = ("connection_bounds", "required_connections", "parts", "ordering", "unique", "span",
                            "field_cardinality", "references", "occurrence_order", "paired_markers", "value_form")
_STRUCTURE_KEYS_ON_CONNECTIONS = ("acyclic", "kind_compatibility", "exclusive_target", "end_multiplicity",
                                  "value_form")


@cache
def _ontology_paths_by_name() -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for ontology in _DIAGRAM_TYPES.rglob("ontology.yaml"):
        config = parse_yaml(ontology.with_name("config.yaml").read_text(encoding="utf-8"))
        paths[str(config["name"])] = ontology
    return paths


@pytest.mark.parametrize("module", _structured_modules(), ids=lambda module: str(module.name))
def test_every_structure_key_a_type_spells_yields_a_facet(module: DiagramTypeModule) -> None:
    raw = parse_yaml(_ontology_paths_by_name()[str(module.name)].read_text(encoding="utf-8"))
    stated = {
        (key, name)
        for name, entity in (raw.get("entity_types") or {}).items()
        for key in _STRUCTURE_KEYS_ON_KINDS if key in (entity or {})
    } | {
        (key, name)
        for name, connection in (raw.get("connection_types") or {}).items()
        for key in _STRUCTURE_KEYS_ON_CONNECTIONS if (connection or {}).get(key) not in (None, False)
    }
    subjects = {
        getattr(facet, "kind", None) or getattr(facet, "connection", None)
        or getattr(getattr(facet, "subject", None), "kind", None)
        or getattr(getattr(facet, "subject", None), "connection", None)
        for facet in module.structure.facets
    }

    assert {name for _key, name in stated} <= subjects, sorted(stated)
    for key, name in stated:
        assert any(_states(facet, key, name) for facet in module.structure.facets), (key, name)


_KEY_FACET: dict[str, tuple[type, ...]] = {
    "connection_bounds": (EndBound,), "required_connections": (EndBound,), "parts": (Parts,),
    "ordering": (Ordering,), "unique": (Unique,), "span": (Span,), "field_cardinality": (FieldCardinality,),
    "references": (Reference,), "occurrence_order": (OccurrenceOrder,), "paired_markers": (PairedMarkers,),
    "value_form": (ValueForm,), "acyclic": (Acyclic,), "kind_compatibility": (KindCompatibility,),
    "exclusive_target": (ExclusiveTarget,), "end_multiplicity": (EndMultiplicity,),
}


def _states(facet: Facet, key: str, name: str) -> bool:
    if not isinstance(facet, _KEY_FACET[key]):
        return False
    subject = getattr(facet, "subject", None)
    named = {getattr(facet, "kind", None), getattr(facet, "connection", None),
             getattr(subject, "kind", None), getattr(subject, "connection", None)}
    return name in named
