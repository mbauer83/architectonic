"""What an activity diagram's legend explains: where a flow starts and ends, and the kinds of node it draws.

Each kind of step this diagram states (`diagram-entities`) gets its mark against the name the ontology
declares for it; the start and the ends get theirs where the body draws them (`flow_marks_drawn`). Swimlanes
and notes are left out: each already says what it is in its own words.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.diagram_types.activity.renderer import FLOW_MARKS, flow_marks_drawn
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.infrastructure.rendering.legend_marks import grouped_by_mark, kind_label, mark_rows

#: How each kind of node is drawn, in the order a reader meets them. A frame is named in words: no
#: character draws one around other steps.
_NODE_MARKS: Mapping[str, str] = {
    "action": "▢",
    "decision": "◇",
    "switch": "◇",
    "fork": "▬",
    "object_node": "▭",
    "partition": "titled frame",
    "interruptible_region": "dashed frame",
}


def _drawn(entities: Mapping[str, object], kind: str) -> bool:
    items = entities.get(kind)
    return isinstance(items, list) and any(isinstance(item, Mapping) for item in items)


def activity_legend(drawn: DrawnDiagram) -> DiagramLegend:
    """The start, ends and node kinds *drawn* draws, each against its declared name."""
    flow = flow_marks_drawn(drawn.authored)
    labels = drawn.type_labels
    ends = tuple((glyph, kind_label(name, labels)) for line, (glyph, name) in FLOW_MARKS.items() if line in flow)
    nodes = tuple(
        (mark, kind_label(kind, labels)) for kind, mark in _NODE_MARKS.items() if _drawn(drawn.diagram_entities, kind)
    )
    return DiagramLegend(rows=(*mark_rows(ends, mark="mark", means="flow"),
                              *mark_rows(grouped_by_mark(nodes), mark="mark", means="node")))
