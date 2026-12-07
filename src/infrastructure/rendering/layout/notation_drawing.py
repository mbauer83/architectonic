"""The decorations a relationship notation names, drawn: the markup for an arrowhead, a triangle, a diamond, a ball.

The drawing side of `relation_notation` for a rendered picture, as `drawn_notation` is its reading side:
what is drawn here reads back there as the marker it was drawn for. Each decoration is drawn in one
frame — its tip at the origin, pointing along +x — and handed to `relation_decorations`, which places it
at a relation's end the way it places every other decoration.

The sizes are PlantUML's own, measured from its pictures, so a corrected end sits beside an uncorrected
one at the same scale: a filled arrow 9 long and 8 wide, notched 4 back; a triangle 18 by 12; a diamond 12
by 8. An open arrow is a filled arrow's outline without its notch and its fill, and a ball is 6 across.
"""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree.ElementTree import Element

from src.domain.diagrams.layout.geometry import Point
from src.domain.ontology_representation.relation_notation import EndMarker, LineStyle
from src.infrastructure.rendering.layout._svg_drawing import SVG_NAMESPACE, style_of
from src.infrastructure.rendering.layout.relation_decorations import EndFrame
from src.infrastructure.rendering.layout.svg_path_data import written_number

#: The frame every decoration here is drawn in: its tip at the origin, pointing along +x.
DRAWN_AT = EndFrame(Point(0.0, 0.0), (1.0, 0.0))

#: The dash pattern of each line style, as PlantUML strokes it.
DASHES: dict[LineStyle, str | None] = {"solid": None, "dashed": "7,7", "dotted": "1,3"}

_ARROW_OUTLINE = ((0.0, 0.0), (-9.0, -4.0), (-5.0, 0.0), (-9.0, 4.0))
_OPEN_ARROW_OUTLINE = ((-9.0, -4.0), (0.0, 0.0), (-9.0, 4.0))
_TRIANGLE_OUTLINE = ((0.0, 0.0), (-18.0, -6.0), (-18.0, 6.0))
_DIAMOND_OUTLINE = ((0.0, 0.0), (-6.0, -4.0), (-12.0, 0.0), (-6.0, 4.0))
_BALL_RADIUS = 3.0


@dataclass(frozen=True)
class Stroke:
    """The colour and weight a relation's line is drawn with, which its decorations are drawn with too."""

    colour: str = "#181818"
    width: str = "1"

    @classmethod
    def of(cls, line: Element) -> Stroke:
        style = style_of(line)
        return cls(style.get("stroke", cls.colour), style.get("stroke-width", cls.width))

    @property
    def style(self) -> str:
        return f"stroke:{self.colour};stroke-width:{self.width};"


@dataclass(frozen=True)
class Decoration:
    """One end's decoration in the frame `DRAWN_AT`, and how far short of its tip the line stops."""

    drawing: tuple[Element, ...]
    gap: float


def _element(tag: str, stroke: Stroke, *, filled: bool, **attributes: str) -> Element:
    return Element(
        f"{{{SVG_NAMESPACE}}}{tag}",
        {"fill": stroke.colour if filled else "none", **attributes, "style": stroke.style},
    )


def _written(points: tuple[tuple[float, float], ...]) -> str:
    return ",".join(f"{written_number(x)},{written_number(y)}" for x, y in points)


def _polygon(outline: tuple[tuple[float, float], ...], stroke: Stroke, *, filled: bool) -> Element:
    return _element("polygon", stroke, filled=filled, points=_written((*outline, outline[0])))


def decoration(marker: EndMarker, stroke: Stroke) -> Decoration:
    """The decoration *marker* names, drawn with *stroke*."""
    match marker:
        case "none":
            return Decoration((), 0.0)
        case "filled-arrow":
            return Decoration((_polygon(_ARROW_OUTLINE, stroke, filled=True),), 5.0)
        case "open-arrow":
            start, *rest = _OPEN_ARROW_OUTLINE
            path = f"M{_written((start,))} " + " ".join(f"L{_written((point,))}" for point in rest)
            return Decoration((_element("path", stroke, filled=False, d=path),), 0.0)
        case "hollow-triangle":
            return Decoration((_polygon(_TRIANGLE_OUTLINE, stroke, filled=False),), 18.0)
        case "filled-diamond" | "hollow-diamond":
            return Decoration((_polygon(_DIAMOND_OUTLINE, stroke, filled=marker == "filled-diamond"),), 12.0)
        case "ball":
            radius = written_number(_BALL_RADIUS)
            ball = _element(
                "ellipse", stroke, filled=True, cx=written_number(-_BALL_RADIUS), cy="0", rx=radius, ry=radius
            )
            return Decoration((ball,), 2 * _BALL_RADIUS)
