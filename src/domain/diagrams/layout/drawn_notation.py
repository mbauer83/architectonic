"""Which relationship notation a drawn relation shows: its line style and the decoration at each end.

The picture's side of `relation_notation`. A declaration says "hollow triangle at the target"; a picture
holds a polygon of three corners drawn unfilled where the line meets its target. This reads the second as
the first, so a picture can be asked whether it draws what its relation's type declares — which is how
the notation correction knows what to leave alone, and how its round trip is held: what it draws reads
back as the notation it drew.

Geometry only. A decoration is told by its outline — a ball is a filled ellipse, an open arrow an open
line, a triangle three corners, a diamond four corners round a convex outline, a filled arrow four round a
notched one — never by which renderer drew it or what the relation is called.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from src.domain.diagrams.layout.geometry import Point
from src.domain.diagrams.layout.rendered_picture import DrawnRelation, EndMark, MarkShape
from src.domain.ontology_representation.relation_notation import EndMarker, LineStyle, RelationNotation

#: The longest dash a dotted line draws. PlantUML dots at 1 and dashes at 7; a dash this short reads as a dot.
_LONGEST_DOT = 2.0

#: How close two corners are to be one: a closed outline repeats its first corner last.
_SAME_CORNER = 0.01

_A_TRIANGLE, _FOUR_CORNERS = 3, 4


@dataclass(frozen=True)
class NotatedRelation:
    """A relation a diagram states, by the aliases its source and target are drawn under, and its notation."""

    ends: tuple[str, str]
    notation: RelationNotation


def line_style_drawn(dashes: Sequence[float]) -> LineStyle:
    """The line style a stroke with the dash pattern *dashes* shows."""
    if not dashes:
        return "solid"
    return "dotted" if dashes[0] <= _LONGEST_DOT else "dashed"


def _corners(outline: Sequence[Point]) -> list[Point]:
    corners = list(outline)
    if len(corners) > 1 and corners[0].distance_to(corners[-1]) <= _SAME_CORNER:
        corners.pop()
    return corners


def _turn(before: Point, at: Point, after: Point) -> float:
    return (at.x - before.x) * (after.y - at.y) - (at.y - before.y) * (after.x - at.x)


def _is_convex(corners: Sequence[Point]) -> bool:
    turns = [_turn(corners[i - 2], corners[i - 1], corners[i]) for i in range(len(corners))]
    return all(turn > 0 for turn in turns) or all(turn < 0 for turn in turns)


def _polygon_marker(mark: EndMark) -> EndMarker | None:
    corners = _corners(mark.outline)
    if len(corners) == _A_TRIANGLE:
        return None if mark.filled else "hollow-triangle"
    if len(corners) != _FOUR_CORNERS:
        return None
    if _is_convex(corners):
        return "filled-diamond" if mark.filled else "hollow-diamond"
    return "filled-arrow" if mark.filled else None


def end_marker_drawn(marks: Sequence[EndMark]) -> EndMarker | None:
    """The decoration *marks* draw at one end, or None where they draw none the notation names."""
    match tuple(marks):
        case ():
            return "none"
        case (EndMark(shape=MarkShape.ELLIPSE, filled=True),):
            return "ball"
        case (EndMark(shape=MarkShape.LINE, filled=False, outline=outline),) if len(outline) == _A_TRIANGLE:
            return "open-arrow"
        case (EndMark(shape=MarkShape.POLYGON) as mark,):
            return _polygon_marker(mark)
        case _:
            return None


def notation_drawn(relation: DrawnRelation, *, turned: bool) -> RelationNotation | None:
    """The notation *relation* is drawn in, or None where an end draws something the notation does not name.

    *turned* says the picture draws the relation from its target to its source, so its first end is the target.
    """
    at_source, at_target = (relation.second_marks, relation.first_marks) if turned else (
        relation.first_marks, relation.second_marks)
    source, target = end_marker_drawn(at_source), end_marker_drawn(at_target)
    if source is None or target is None:
        return None
    return RelationNotation(line=line_style_drawn(relation.dashes), source=source, target=target)
