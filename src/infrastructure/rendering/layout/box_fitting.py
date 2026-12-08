"""The box rule: where each box of a picture stands once the shapes inside it have moved.

A box is fitted to what it holds now, with the padding the renderer gave it and never narrower than its
title; the arrangement (`arrangement`), the placement of new members (`membership_placement`) and the
canvas (`fittedBoxes`, held to the same answers by `tests/fixtures/layout_geometry/boxes.json`) all ask here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence

from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.rendered_picture import DrawnBox, RenderedPicture, extent_across

#: The least room kept either side of a box's title.
_TITLE_MARGIN = 8.0

#: The most room beside a box's title that is kept as the title's own: enough for the glyph an element holding
#: its parts draws before its name. Room beyond it was left for what the box held, not for the title.
_TITLE_ROOM = 24.0


def _union(extents: Sequence[Extent]) -> Extent:
    return Extent(
        min(extent.left for extent in extents), min(extent.top for extent in extents),
        max(extent.right for extent in extents), max(extent.bottom for extent in extents),
    )


def _wide_enough_for_its_title(needed: Extent, box: DrawnBox) -> Extent:
    """*needed* widened about its middle until the box's title fits with the margin PlantUML gave it.

    That margin is the room beside the title, up to `_TITLE_ROOM`: a box whose title set its width keeps it
    as drawn, while a box drawn wide for what it held, with a short title centred over it
    (`shape_drawing.fitted_box`), narrows to what it holds now.
    """
    across = extent_across(box.words)
    if across is None:
        return needed
    title, drawn = across[1] - across[0], box.extent
    beside = min(across[0] - drawn.left, drawn.right - across[1], _TITLE_ROOM)
    least = title + 2 * max(_TITLE_MARGIN, beside)
    if needed.width >= least:
        return needed
    grow = (least - needed.width) / 2
    return Extent(needed.left - grow, needed.top, needed.right + grow, needed.bottom)


def fitted_boxes(
    picture: RenderedPicture, elements: Mapping[str, Extent], stated: Callable[[str], Extent | None],
) -> dict[str, Extent]:
    """Every box of *picture* where it is drawn now: the box rule, which the canvas keeps too.

    A box is what its contents need — the elements where *elements* has them now, the boxes inside it
    fitted the same way — with the padding the renderer gave it, never narrower than its title, and
    grown to take in what *stated* reaches for it; never narrowed. `tests/fixtures/layout_geometry/
    boxes.json` holds the canvas's `fittedBoxes` to the same answers.

    An element *elements* does not have is not placed yet and sizes nothing, and a box holding elements
    none of which is placed is not answered: it stands nowhere yet (`membership_placement`, which places
    new members over an arrangement). An empty box is answered as drawn.
    """
    children: dict[str | None, list[str]] = defaultdict(list)
    for shape in (*picture.boxes.values(), *picture.elements.values()):
        children[shape.inside].append(shape.alias)
    boxes: dict[str, Extent] = {}

    def holds(alias: str) -> tuple[bool, bool]:
        """Whether the box *alias* holds any element, and any element that is placed."""
        found = [(True, child in elements) if child in picture.elements else holds(child)
                 for child in children.get(alias, [])]
        return any(some for some, _ in found), any(placed for _, placed in found)

    def standing(alias: str) -> bool:
        return alias in elements or (alias in picture.boxes and holds(alias) != (True, False))

    def now(alias: str) -> Extent:
        return elements[alias] if alias in elements else fit(alias)

    def fit(alias: str) -> Extent:
        if alias in boxes:
            return boxes[alias]
        box, held = picture.boxes[alias], children.get(alias, [])
        inside = [child for child in held if standing(child)]
        drawn = needed = box.extent
        if inside:
            # The renderer's padding is measured against everything it drew inside, placed or not.
            before = _union([extent for child in held if (extent := picture.extent_of(child)) is not None])
            after = _union([now(child) for child in inside])
            needed = Extent(
                after.left - (before.left - drawn.left), after.top - (before.top - drawn.top),
                after.right + (drawn.right - before.right), after.bottom + (drawn.bottom - before.bottom),
            )
        needed = _wide_enough_for_its_title(needed, box)
        reach = stated(alias)
        boxes[alias] = needed if reach is None else _union([needed, reach])
        return boxes[alias]

    for alias in picture.boxes:
        if standing(alias):
            fit(alias)
    return boxes
