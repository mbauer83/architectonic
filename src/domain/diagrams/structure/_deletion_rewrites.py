"""How what *names* a deleted node is rewritten: references, and the spans that start or end on it.

Split from `deletion.py`, which decides what goes; this decides what the survivors say afterwards.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import EndBound, Reference, Span
from src.domain.diagrams.structure.paths import ValueRewrite, items_at, rewrite_at, values_at

#: What an `ask` reference becomes: a chosen node, cleared, or (unresolved) dropped.
type AskedTarget = str | None | Literal["clear"]


def held_by(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> tuple[str, ...]:
    """The nodes placed in `node_id` — the sources of placement bounds that end at its kind."""
    kind = content.kind_of(node_id)
    placing = {
        bound.connection for bound in declaration.of_type(EndBound)
        if bound.role == "placement" and kind in bound.ends and bound.direction == "out"
    }
    return tuple(
        link.source for link in content.links_to(node_id)
        if link.connection_type in placing and content.node(link.source) is not None
    )


def referenced_by_asking(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> tuple[str, ...]:
    """The nodes whose `ask` references name `node_id` (other than itself)."""
    kind = str(content.kind_of(node_id))
    return tuple(dict.fromkeys(
        node.id
        for reference in declaration.references_to(kind) if reference.on_target_delete == "ask"
        for node in content.of_kind(reference.kind)
        if node.id != node_id and node_id in values_at(node.fields, reference.path)
    ))


def rewrite_references(
    content: DiagramContent, declaration: StructureDeclaration, removed: tuple[str, ...], asked: AskedTarget,
) -> tuple[tuple[str, ...], tuple[Node, ...]]:
    """The ids whose fields changed, and every surviving node as it reads afterwards."""
    gone = frozenset(removed)
    rewritten: list[str] = []
    survivors: list[Node] = []
    for node in content.nodes:
        if node.id in gone:
            continue
        fields = _references_rewritten(content, declaration, node, gone, asked)
        fields = _spans_rewritten(content, declaration, node.kind, fields, gone) if fields is not None else None
        if fields is None:
            continue
        if fields != dict(node.fields):
            rewritten.append(node.id)
            survivors.append(node.with_fields(fields))
        else:
            survivors.append(node)
    return tuple(rewritten), tuple(survivors)


def _previous_surviving(content: DiagramContent, removed_id: str, gone: frozenset[str]) -> str | None:
    kind = content.kind_of(removed_id)
    ordered = [node.id for node in content.of_kind(str(kind))]
    earlier = ordered[: ordered.index(removed_id)] if removed_id in ordered else []
    return next((node_id for node_id in reversed(earlier) if node_id not in gone), None)


def _references_rewritten(
    content: DiagramContent, declaration: StructureDeclaration, node: Node, gone: frozenset[str], asked: AskedTarget,
) -> dict[str, object] | None:
    """The node's fields with its references to removed nodes rewritten, or None if it goes too."""
    fields: dict[str, object] = dict(node.fields)
    for reference in (ref for ref in declaration.of_type(Reference) if ref.kind == node.kind):
        before = values_at(fields, reference.path)
        if not gone.intersection(before):
            continue
        fields = rewrite_at(fields, reference.path, _rewrite_for(content, reference, gone, asked))
        if len(before) >= reference.minimum > len(values_at(fields, reference.path)):
            return None
    return fields


def _rewrite_for(
    content: DiagramContent, reference: Reference, gone: frozenset[str], asked: AskedTarget,
) -> ValueRewrite:
    def rewrite(value: str) -> str | None:
        if value not in gone:
            return value
        match reference.on_target_delete:
            case "reanchor-previous":
                return _previous_surviving(content, value, gone)
            case "ask" if asked not in (None, "clear"):
                return str(asked)
            case _:
                return None

    return rewrite


def _spans_rewritten(
    content: DiagramContent, declaration: StructureDeclaration, kind: str, fields: dict[str, object],
    gone: frozenset[str],
) -> dict[str, object] | None:
    for span in (facet for facet in declaration.of_type(Span) if facet.kind == kind):
        order = [node.id for node in content.of_kind(span.over)]
        if span.operands is None:
            anchored = _reanchored(fields, span, order, gone)
            if anchored is None:
                return None
            fields = {**fields, **anchored}
            continue
        operands = [
            {**operand, **anchored}
            for operand in items_at(fields, span.operands) if isinstance(operand, Mapping)
            for anchored in (_reanchored(operand, span, order, gone),) if anchored is not None
        ]
        if not operands:
            return None
        if span.operands in fields:
            fields = {**fields, span.operands: operands}
    return fields


def _reanchored(
    operand: Mapping[str, object], span: Span, order: list[str], gone: frozenset[str],
) -> dict[str, object] | None:
    """The operand's bounds moved inward past removed nodes, or None when nothing in it survives."""
    start, end = str(operand.get(span.start)), str(operand.get(span.end))
    if start not in order or end not in order:
        return {}
    inside = [node_id for node_id in order[order.index(start): order.index(end) + 1] if node_id not in gone]
    return {span.start: inside[0], span.end: inside[-1]} if inside else None
