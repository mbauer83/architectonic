"""A class card drawn at a size a layout states: its compartments kept, not its text set again.

A class picture draws a card as a heading — the glyph, the stereotype, the name, centred — over compartments of
rows, each row a mark and its text set from the card's left, divided by lines across the card's width. Setting
that text again as one label, as an element's is (`shape_drawing.resized_element`), would run the rows into each
other and leave the dividing lines where they were. So a card resized keeps every row where it was set against
its left side, keeps its heading centred over it, and stretches its outline and its dividing lines to the new
width; height it gains is room below its last row. A card is never drawn smaller than the renderer drew it:
its rows are text, and the size it was drawn at is the room they need.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace
from xml.etree.ElementTree import Element

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import Placed
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.rendering.layout._svg_drawing import numbers_of, tag_of
from src.infrastructure.rendering.layout.svg_markup import Motion, drawn_extent, fitted, moved

#: How far inside the card's side a dividing line may start or end and still run across it.
_ACROSS_MARGIN = 2.0


def dividing_lines(group: Element, drawn: Extent) -> list[Element]:
    """The lines across the card drawn at *drawn* that divide its compartments; none for a shape with none."""
    lines = []
    for part in group:
        if tag_of(part) != "line":
            continue
        x1, x2, y1, y2 = numbers_of(part, "x1", "x2", "y1", "y2")
        if y1 == y2 and min(x1, x2) <= drawn.left + _ACROSS_MARGIN and max(x1, x2) >= drawn.right - _ACROSS_MARGIN:
            lines.append(part)
    return lines


def _stretched(line: Element, drawn: Extent, to: Extent) -> Element:
    x1, x2, y = numbers_of(line, "x1", "x2", "y1")
    stretched = Element(line.tag, dict(line.attrib))
    dy = to.top - drawn.top
    stretched.set("x1", str(round(min(x1, x2) - drawn.left + to.left, 4)))
    stretched.set("x2", str(round(max(x1, x2) - drawn.right + to.right, 4)))
    stretched.set("y1", str(round(y + dy, 4)))
    stretched.set("y2", str(round(y + dy, 4)))
    return stretched


def card_size(drawn: Extent, to: Extent) -> Extent:
    """*to*, never narrower nor shorter than the card was drawn: the room its rows need."""
    return Extent(to.left, to.top, to.left + max(to.width, drawn.width), to.top + max(to.height, drawn.height))


def resized_card(group: Element, drawn: Extent, to: Extent) -> Element:
    """The card drawn in *group* at *drawn*, at the size *to* states: rows kept at its left, heading centred."""
    to = card_size(drawn, to)
    outline, *rest = list(group)
    dividers = dividing_lines(group, drawn)
    heading_ends = min(numbers_of(line, "y1")[0] for line in dividers)
    centred = Motion.shift(to.centre.x - drawn.centre.x, to.top - drawn.top)
    kept_left = Motion.shift(to.left - drawn.left, to.top - drawn.top)
    resized = Element(group.tag, dict(group.attrib))
    resized.append(fitted(outline, drawn, to))
    for part in rest:
        if any(part is line for line in dividers):
            resized.append(_stretched(part, drawn, to))
            continue
        extent = drawn_extent(part)
        in_heading = extent is not None and extent.bottom <= heading_ends
        resized.append(moved(part, centred if in_heading else kept_left))
    return resized


def cards_kept_whole(
    shapes: Mapping[str, Element], picture: RenderedPicture, diagram: LaidOutDiagram,
) -> LaidOutDiagram:
    """*diagram* with every card its layout sizes smaller than the renderer drew it sized as drawn instead, so the
    lines are routed round the card as it is drawn (`card_size`)."""
    instances = diagram.instance_by_alias
    grown: dict[str, Placed] = {}
    for alias, element in picture.elements.items():
        stated = diagram.layout.elements.get(instances.get(alias, ""))
        if stated is None or stated.w is None or stated.h is None or alias not in shapes:
            continue
        drawn = element.extent
        if dividing_lines(shapes[alias], drawn) and (stated.w < drawn.width or stated.h < drawn.height):
            grown[instances[alias]] = replace(
                stated, w=max(stated.w, math.ceil(drawn.width)), h=max(stated.h, math.ceil(drawn.height)))
    if not grown:
        return diagram
    return replace(diagram, layout=replace(diagram.layout, elements={**diagram.layout.elements, **grown}))
