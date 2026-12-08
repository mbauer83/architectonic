"""A data-type card's header finished after PlantUML: no header text drawn against the card's spot.

PlantUML sets a card's header — the stereotype over the name — beside the circled letter it draws as the
card's spot. It leaves the name a few pixels clear of the spot, but where the stereotype is the header's
widest line (a short name under «primitive» or «datatype») it sets the stereotype a pixel from it, and
the guillemet reads as touching the circle. No setting of PlantUML's moves one without the other: its
padding is global, and widening every card to fix one line changes every picture.

So the picture is finished here, as the type's own step after PlantUML (`laid_out_rendering`): each header
line that comes nearer the spot than the name does is set as far from it as the name is, inside the card
— moved right where the card has room, and set a little smaller where it has none. Nothing else is
changed: no card, spot, line or position, and a picture no card of which needed it is handed back byte
for byte. A picture this project cannot read is handed back as PlantUML drew it, with a warning: a
stereotype against its spot is better than no picture.
"""

from __future__ import annotations

from collections.abc import Iterable
from xml.etree.ElementTree import Element

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.rendered_picture import NotReadable
from src.infrastructure.rendering.layout._svg_drawing import Unreadable, numbers_of, outline_extent, tag_of
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_drawing
from src.infrastructure.rendering.layout.svg_markup import drawn_extent, written_svg

#: How far a header line is kept from the spot, and from the card's right edge: what PlantUML leaves its name.
CLEARANCE = 3.0


def _warning(met: str) -> str:
    return f"Card headers drawn as PlantUML drew them: the picture could not be read ({met})"


def _children(group: Element, tag: str) -> list[Element]:
    return [child for child in group if tag_of(child) == tag]


def _beside(line: Extent, spot: Extent) -> bool:
    """Whether a header line is set on the spot's rows, where it can come against it."""
    return line.top < spot.bottom and line.bottom > spot.top


def _cleared(line: Element, *, start: float, end: float) -> bool:
    """*line* set to start at *start* and end by *end*, smaller only where that span is narrower than the line.

    Returns whether it was changed: a line already clear of the spot is left as drawn.
    """
    x, width, size = numbers_of(line, "x", "textLength", "font-size")
    if x >= start:
        return False
    room = end - start
    if room <= 0:
        return False
    fitted = min(width, room)
    line.set("x", f"{start + (room - fitted) / 2:.4f}")
    if fitted < width:
        line.set("textLength", f"{fitted:.4f}")
        line.set("font-size", f"{size * fitted / width:.4f}".rstrip("0").rstrip("."))
    return True


def _card_cleared(card: Element) -> bool:
    """*card*'s header lines set clear of its spot; whether any had to be. A shape with no spot has none."""
    outlines, spots = _children(card, "rect"), _children(card, "ellipse")
    if not outlines or not spots:
        return False
    frame, spot = outline_extent(outlines[0]), outline_extent(spots[0])
    start, end = spot.right + CLEARANCE, frame.right - CLEARANCE
    lines = [text for text in _children(card, "text") if (extent := drawn_extent(text)) and _beside(extent, spot)]
    changed = [_cleared(line, start=start, end=end) for line in lines]
    return any(changed)


def _any_cleared(cards: Iterable[Element]) -> bool:
    """Every card in *cards* cleared — all of them, not only up to the first that needed it."""
    changed = [_card_cleared(card) for card in cards]
    return any(changed)


def stereotypes_clear_of_spots(plantuml_svg: str) -> tuple[str, list[str]]:
    """*plantuml_svg* with every card's header lines set clear of its spot; and a warning where it could not be.

    The reading is this call's own parse of the picture, so its markup is changed in place and written out whole.
    """
    drawing = read_rendered_drawing(plantuml_svg)
    if isinstance(drawing, NotReadable):
        return plantuml_svg, [_warning(drawing.met)]
    try:
        changed = _any_cleared(drawing.shapes.values())
    except Unreadable as unreadable:
        return plantuml_svg, [_warning(unreadable.met)]
    return (written_svg(drawing.root), []) if changed else (plantuml_svg, [])
