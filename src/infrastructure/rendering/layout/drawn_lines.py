"""Where each line of a picture runs and where its texts sit, by the key a layout states its route under.

A canvas that shapes lines by hand (DT-28: moving a segment, dragging a label or the text at an end) needs each
line's course from its source, where its label is, and where the text at each end is — in the terms its edits are
stated in. The picture is read by the one reader of PlantUML's structure and joined to the diagram's relations by
the composer's own join (`relation_keys_by_index`), so the line a canvas offers to move is the line the composer
draws from what it states.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.diagrams.layout.route_quality import square_course
from src.domain.diagrams.layout.text_clearance import text_extent
from src.infrastructure.rendering.layout.relation_identities import relation_keys_by_index


@dataclass(frozen=True)
class DrawnLine:
    """One line as drawn: the key its route is stated under, and the rest from its source to its target."""

    key: str
    #: Its corners, from the end at its source to the end at its target.
    course: list[Point]
    #: Where its label is set; None for a line with none.
    label: Extent | None
    #: Where the text at its source end, then at its target end, is set (a multiplicity, a role); None where none.
    ends: list[Extent | None]
    #: Whether its source end, then its target end, draws a decoration (a head, a diamond).
    decorated: list[bool]


def drawn_lines(picture: RenderedPicture, diagram: LaidOutDiagram) -> list[DrawnLine]:
    """Every line of *picture* that *diagram* states a relation for, by its key."""
    lines: list[DrawnLine] = []
    for index, drawn_as in sorted(relation_keys_by_index(picture, diagram.relations).items()):
        relation = picture.relations[index]
        course = list(square_course(relation.path))
        ends = [text_extent(words) for words in relation.end_words]
        decorated = [bool(relation.first_marks), bool(relation.second_marks)]
        if drawn_as.turned:
            course, ends, decorated = course[::-1], ends[::-1], decorated[::-1]
        lines.append(DrawnLine(drawn_as.key, course, text_extent(relation.words), ends, decorated))
    return lines
