"""The facets about order along an array — spans, first/last occurrences, paired markers."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.facets import OccurrenceOrder, PairedMarkers, Span
from src.domain.diagrams.structure.findings import StructureFinding, generic_finding
from src.domain.diagrams.structure.paths import items_at


@dataclass(frozen=True)
class SpanRange:
    """One operand's range as positions in the ordered kind, both inclusive."""

    owner: str
    start: int
    end: int


def operand_records(node: Node, facet: Span) -> tuple[Mapping[str, object], ...]:
    if facet.operands is None:
        return (node.fields,)
    return tuple(item for item in items_at(node.fields, facet.operands) if isinstance(item, Mapping))


def _positions(content: DiagramContent, kind: str) -> dict[str, int]:
    return {node.id: index for index, node in enumerate(content.of_kind(kind))}


def span_ranges(content: DiagramContent, facet: Span) -> dict[str, tuple[SpanRange, ...] | str]:
    """Each spanning node's operand ranges, or why they cannot be read."""
    position = _positions(content, facet.over)
    ranges: dict[str, tuple[SpanRange, ...] | str] = {}
    for node in content.of_kind(facet.kind):
        operands = operand_records(node, facet)
        bounds = [(position.get(str(op.get(facet.start))), position.get(str(op.get(facet.end)))) for op in operands]
        found = [SpanRange(node.id, start, end) for start, end in bounds if start is not None and end is not None]
        ranges[node.id] = (
            f"names a {facet.over} that is not there" if len(found) != len(operands)
            else "runs backwards" if any(item.start > item.end for item in found)
            else "has operands that are not contiguous and in order" if any(
                later.start != earlier.end + 1 for earlier, later in zip(found, found[1:], strict=False))
            else tuple(found)
        )
    return ranges


def check_span(content: DiagramContent, facet: Span) -> Iterator[StructureFinding]:
    ranges = span_ranges(content, facet)
    readable: dict[str, tuple[SpanRange, ...]] = {}
    for owner, stated in ranges.items():
        if isinstance(stated, str):
            yield generic_finding("span", facet.severity, "contradiction", (owner,), f"{facet.kind} '{owner}' {stated}")
        elif stated:
            readable[owner] = stated
    owners = list(readable)
    for index, first in enumerate(owners):
        for second in owners[index + 1:]:
            if not _nests_or_apart(readable[first], readable[second], facet):
                yield generic_finding(
                    "span", facet.severity, "contradiction", (first, second),
                    f"{facet.kind} '{first}' and '{second}' overlap without one lying inside an operand of the other",
                )


def _nests_or_apart(first: tuple[SpanRange, ...], second: tuple[SpanRange, ...], facet: Span) -> bool:
    outer_a, outer_b = (first[0].start, first[-1].end), (second[0].start, second[-1].end)
    if outer_a[1] < outer_b[0] or outer_b[1] < outer_a[0]:
        return True
    if facet.nesting == "disjoint":
        return False
    return _inside_one_operand(outer_b, first) or _inside_one_operand(outer_a, second)


def _inside_one_operand(inner: tuple[int, int], outer: tuple[SpanRange, ...]) -> bool:
    return any(operand.start <= inner[0] and inner[1] <= operand.end for operand in outer)


def _timeline(content: DiagramContent, kind: str, of: str) -> tuple[str, ...]:
    """The nodes of `kind`, in array order, with any connection to `of`."""
    return tuple(
        node.id for node in content.of_kind(kind) if any(link.target == of for link in content.links_from(node.id))
    )


def check_occurrence_order(content: DiagramContent, facet: OccurrenceOrder) -> Iterator[StructureFinding]:
    marked: dict[str, list[str]] = {}
    for node in content.of_kind(facet.kind):
        if facet.when.is_met_by(node.fields):
            for link in content.links_from(node.id, facet.end):
                marked.setdefault(link.target, []).append(node.id)
    for timeline_of, nodes in marked.items():
        timeline = _timeline(content, facet.kind, timeline_of)
        if facet.once and len(nodes) > 1:
            yield generic_finding(
                "occurrence-order", facet.severity, "contradiction", tuple(nodes),
                f"'{timeline_of}' has {len(nodes)} of them; it may have one",
            )
        expected = timeline[0] if facet.position == "first" else timeline[-1]
        for node_id in nodes:
            if node_id != expected:
                yield generic_finding(
                    "occurrence-order", facet.severity, "contradiction", (node_id,),
                    f"'{node_id}' must be the {facet.position} on '{timeline_of}', and '{expected}' is",
                )


def check_paired_markers(content: DiagramContent, facet: PairedMarkers) -> Iterator[StructureFinding]:
    opened: dict[str, int] = {}
    for node in content.of_kind(facet.kind):
        if node.fields.get(facet.close_field) is True:
            for link in content.links_from(node.id, facet.close_end):
                if opened.get(link.target, 0) == 0:
                    yield generic_finding(
                        "paired-markers", facet.severity, "contradiction", (node.id,),
                        f"'{node.id}' closes a span on '{link.target}', which has none open",
                    )
                else:
                    opened[link.target] -= 1
        if node.fields.get(facet.open_field) is True:
            for link in content.links_from(node.id, facet.open_end):
                opened[link.target] = opened.get(link.target, 0) + 1
