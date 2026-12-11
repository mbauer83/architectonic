"""What a sequence diagram's legend explains: the sorts of message it draws, and the participants' figures.

A message's sort (`arrow`, declared on `message` in `ontology.yaml`) is what its line, head and ends say,
so each sort drawn gets its line against the sort's declared name. A lifeline's participant type decides
the figure at its head, named in words. Only what this diagram draws, read from its own statements: the
renderer draws exactly those.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.diagram_types.sequence._lifelines import PARTICIPANT_FIGURES, participant_keyword
from src.diagram_types.sequence._messages import DEFAULT_SORT, MESSAGE_GLYPHS
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.infrastructure.rendering.legend_marks import grouped_by_mark, kind_label, mark_rows


def _records(entities: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    raw = entities.get(key)
    return [item for item in raw if isinstance(item, Mapping)] if isinstance(raw, list) else []


def sequence_legend(drawn: DrawnDiagram) -> DiagramLegend:
    """The message lines and participant figures *drawn* draws, each against its declared name."""
    sorts = {str(message.get("arrow") or DEFAULT_SORT) for message in _records(drawn.diagram_entities, "message")}
    participants = {participant_keyword(lifeline) for lifeline in _records(drawn.diagram_entities, "lifeline")}
    messages = tuple((glyph, kind_label(sort)) for sort, glyph in MESSAGE_GLYPHS.items() if sort in sorts)
    figures = tuple(
        (figure, kind_label(keyword)) for keyword, figure in PARTICIPANT_FIGURES.items() if keyword in participants
    )
    return DiagramLegend(rows=(
        *mark_rows(grouped_by_mark(messages), mark="line", means="message"),
        *mark_rows(figures, mark="figure", means="participant"),
    ))
