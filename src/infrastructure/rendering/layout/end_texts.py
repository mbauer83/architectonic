"""Where the text at a relation's end goes when the end moves: a multiplicity, a role name, a qualifier.

UML sets these at each end of a line, not along it, so a line drawn again carries each with its own end
rather than with its label. A run of end text keeps the side of the line it was set on and stays upright:
it is set just off the end, beside the line, as far from the line and from the shape as half its own size
and a margin — never on the line, never over the end's decoration. A qualifier is a box on the end itself,
against the shape's border, with the line running into it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.layout.geometry import Extent, Point
from src.infrastructure.rendering.layout.relation_decorations import EndFrame

#: How far an end text is set back from the shape's border, along the line.
_ALONG = 4.0

#: How far an end text is set off the line, beside the decoration the end may draw (half a diamond's width).
_ACROSS = 8.0


@dataclass(frozen=True)
class Shift:
    dx: float
    dy: float


def _normal(heading: tuple[float, float]) -> tuple[float, float]:
    return -heading[1], heading[0]


def _half_along(extent: Extent, direction: tuple[float, float]) -> float:
    return abs(direction[0]) * extent.width / 2 + abs(direction[1]) * extent.height / 2


def _side(text: Extent, frame: EndFrame) -> float:
    """Which side of the line the text was set on: +1 the side the line's normal points to, -1 the other."""
    normal = _normal(frame.heading)
    offset = (text.centre.x - frame.at.x) * normal[0] + (text.centre.y - frame.at.y) * normal[1]
    return -1.0 if offset < 0 else 1.0


def end_text_shift(text: Extent, drawn: EndFrame, wanted: EndFrame) -> Shift:
    """How far the end text set over *text* at the end framed by *drawn* moves to sit at *wanted*."""
    heading, normal, side = wanted.heading, _normal(wanted.heading), _side(text, drawn)
    back = _ALONG + _half_along(text, heading)
    off = side * (_ACROSS + _half_along(text, normal))
    centre = Point(
        wanted.at.x - heading[0] * back + normal[0] * off,
        wanted.at.y - heading[1] * back + normal[1] * off,
    )
    return Shift(centre.x - text.centre.x, centre.y - text.centre.y)


def end_box_shift(box: Extent, wanted: EndFrame) -> Shift:
    """How far a qualifier box moves to sit on the end framed by *wanted*, against the shape's border."""
    back = _half_along(box, wanted.heading)
    centre = Point(wanted.at.x - wanted.heading[0] * back, wanted.at.y - wanted.heading[1] * back)
    return Shift(centre.x - box.centre.x, centre.y - box.centre.y)
