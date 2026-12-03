"""Which nodes a spanning node's operands cover: the one reading of a declared `Span`.

Read by the span facet's own check, and by a module rule that has to know which operand a node lies
in — a sequence reply is answered within its operand of an alternative, not along the whole page.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.facets import Span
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
