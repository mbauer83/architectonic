"""What a rendered picture's text decides: a label wider than its shape, and a relation's label drawn
over an element or across a box's border.

The second is asked of every picture, whoever placed the label. A long label on a short line has no room
beside it: the layout engine sets it over the elements the line joins, and so does a stated layout that
leaves less room than the label needs. Read line by line, since a label of three lines is not the
rectangle round all three.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.picture_findings import PictureDefect, PictureFinding
from src.domain.diagrams.layout.rendered_picture import (
    DrawnBox,
    DrawnElement,
    MeasuredWord,
    RenderedPicture,
    extent_across,
)
from src.domain.diagrams.layout.text_clearance import text_extent

#: How far a label may reach past its shape's side and still count as within it: rounding, and the
#: half-stroke the outline is drawn with.
_LABEL_MARGIN = 1.0


def _label_is_wider(shape: DrawnElement | DrawnBox) -> bool:
    """Whether the text set *inside* the shape reaches past its sides.

    Text set outside it is not asked about: a shape drawn as a symbol — an actor, a control, an
    interface — carries its label beneath, where it is as wide as it needs to be.
    """
    across = extent_across(
        tuple(word for word in shape.words if shape.extent.top <= word.start.y <= shape.extent.bottom)
    )
    if across is None:
        return False
    left, right = across
    return left < shape.extent.left - _LABEL_MARGIN or right > shape.extent.right + _LABEL_MARGIN


def labels_wider_than_shapes(picture: RenderedPicture) -> list[PictureFinding]:
    return [
        PictureFinding(PictureDefect.LABEL_WIDER_THAN_SHAPE, (shape.alias,))
        for shape in (*picture.elements.values(), *picture.boxes.values())
        if _label_is_wider(shape)
    ]


def _lines_of(words: Sequence[MeasuredWord]) -> Iterator[Extent]:
    """The rectangle of each line of a run of words: the words set on one baseline."""
    for baseline in sorted({word.start.y for word in words}):
        line = text_extent([word for word in words if word.start.y == baseline])
        if line is not None:
            yield line


#: How much of a line's width must lie over a shape before the line counts as set over it.
_OVER_BY = 4.0


def _is_set_over(shape: Extent, line: Extent) -> bool:
    """Whether a line of text is set over *shape*: more than half its height, and more than a letter of
    its width. A line's rectangle is taller than its letters, so a label set right under an element, or
    right above one, shares a few units of height with it and is not over it."""
    shared = shape.overlap_with(line)
    return shared is not None and shared.width > _OVER_BY and shared.height > line.height / 2


def _crosses_the_border_of(box: Extent, line: Extent) -> bool:
    """Whether *line* lies partly inside *box* and partly outside it."""
    return _is_set_over(box, line) and not box.encloses(line)


def relation_labels_over_shapes(picture: RenderedPicture) -> list[PictureFinding]:
    """Each relation whose label is set over an element, or across the border of a box, once per shape."""
    findings: list[PictureFinding] = []
    for relation in picture.relations:
        lines = list(_lines_of(relation.words))
        if not lines:
            continue
        over = [
            *(alias for alias, element in picture.elements.items()
              if any(_is_set_over(element.extent, line) for line in lines)),
            *(alias for alias, box in picture.boxes.items()
              if any(_crosses_the_border_of(box.extent, line) for line in lines)),
        ]
        findings.extend(PictureFinding(PictureDefect.LABEL_OVER_SHAPE, (*relation.ends, alias)) for alias in over)
    return findings
