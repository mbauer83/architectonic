"""The boxes an editing session keeps that hold nothing, drawn into the picture its editor arranges.

A saved diagram holds no empty box, and the renderer draws none: a grouping nothing settles in has no cluster in
PlantUML's picture. An editing session keeps one all the same — a box whose last element was taken out or
removed — so its author can put things into it again before saving. The picture a session previews therefore
carries each such box as a box of its own, marked `holds_nothing`: where the session's arrangement puts it,
or below everything drawn, at a size that takes a first element. The save leaves it out (`_empty_boxes`).

A box is told empty from the picture itself: the diagram states it by id, and no drawn box answers to that id.
A box inside an empty one is not drawn apart from it.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from src.domain.diagrams.authored_groupings import GROUPING_ID_KEY
from src.domain.diagrams.layout.box_aliases import BoxKind, empty_grouping_alias
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.layout_block import Layout, read_layout
from src.domain.diagrams.recorded_references import GROUPING_SUBGROUPS_KEY

type Wire = dict[str, object]

#: The size an empty box is drawn at where no arrangement sizes it, and the room kept round it.
_WIDTH, _HEIGHT, _GAP = 220.0, 110.0, 24.0
#: How its label is set: PlantUML's own face is not known for a box it never drew.
_FONT_SIZE, _CHARACTER_WIDTH = 12.0, 7.0
_OUTLINE = {"fill": "none", "stroke": "#6B6B6B", "stroke-width": "1", "stroke-dasharray": "6,4"}


def _undrawn(groupings: object, drawn: frozenset[str]) -> Iterator[Mapping[str, object]]:
    """Each grouping that states an id no drawn box answers to, outermost only, in document order."""
    for entry in groupings if isinstance(groupings, list) else []:
        if not isinstance(entry, Mapping):
            continue
        grouping_id = entry.get(GROUPING_ID_KEY)
        if grouping_id and grouping_id not in drawn:
            yield entry
        else:
            yield from _undrawn(entry.get(GROUPING_SUBGROUPS_KEY), drawn)


def _shapes(drawn: object) -> list[Mapping[str, object]]:
    return [one for one in drawn if isinstance(one, Mapping)] if isinstance(drawn, list) else []


def _as_extent(wire: object) -> Extent | None:
    if not isinstance(wire, Mapping):
        return None
    return Extent(float(wire["left"]), float(wire["top"]), float(wire["right"]), float(wire["bottom"]))


def _as_wire(extent: Extent) -> Wire:
    return {"left": extent.left, "top": extent.top, "right": extent.right, "bottom": extent.bottom}


def _stated(arrangement: Layout, grouping_id: str) -> Extent | None:
    """Where the session's arrangement puts the box *grouping_id*, where it states its place and size."""
    placed = arrangement.boxes.get(grouping_id)
    if placed is None or placed.w is None or placed.h is None:
        return None
    left, top = float(placed.x), float(placed.y)
    return Extent(left, top, left + placed.w, top + placed.h)


def _box(entry: Mapping[str, object], extent: Extent) -> Wire:
    label = str(entry.get("label", ""))
    grouping_id = str(entry[GROUPING_ID_KEY])
    at_x, at_y = extent.left + 8.0, extent.top + _FONT_SIZE + 6.0
    title = Extent(at_x, extent.top + 6.0, at_x + len(label) * _CHARACTER_WIDTH, at_y)
    return {
        "alias": empty_grouping_alias(grouping_id),
        "kind": BoxKind.AUTHORED_GROUPING.value,
        "section": "boxes",
        "key": grouping_id,
        "label": label,
        "extent": _as_wire(extent),
        "inside": None,
        "words": [{"text": label, "x": at_x, "y": at_y, "width": title.width}] if label else [],
        "title_band": _as_wire(Extent(extent.left, extent.top, min(extent.right, title.right + 8.0), at_y + 6.0)),
        "rule": None,
        "holds_nothing": True,
        "drawing": {"tag": "g", "attributes": {}, "text": None, "children": [
            {"tag": "rect", "text": None, "children": [], "attributes": {
                "x": f"{extent.left:g}", "y": f"{extent.top:g}", "width": f"{extent.width:g}",
                "height": f"{extent.height:g}", "rx": "2.5", "ry": "2.5", **_OUTLINE,
            }},
            {"tag": "text", "text": label, "children": [], "attributes": {
                "x": f"{at_x:g}", "y": f"{at_y:g}", "font-family": "sans-serif", "font-size": f"{_FONT_SIZE:g}",
                "fill": "#4A4A4A",
            }},
        ]},
    }


def with_empty_boxes(geometry: Wire, groupings: object, arrangement: Mapping[str, object] | None) -> Wire:
    """*geometry* with a box for every grouping of *groupings* its picture draws none for, and its canvas grown
    to hold them. Unchanged where every stated box is drawn."""
    drawn_boxes, elements = _shapes(geometry["boxes"]), _shapes(geometry["elements"])
    empty = list(_undrawn(groupings, frozenset(str(box["key"]) for box in drawn_boxes if box.get("key"))))
    canvas = _as_extent(geometry.get("canvas"))
    if not empty or canvas is None:
        return geometry
    extents = [
        extent for shape in (*drawn_boxes, *elements) if (extent := _as_extent(shape.get("extent"))) is not None
    ]
    top = max((extent.bottom for extent in extents), default=canvas.top) + _GAP
    left = min((extent.left for extent in extents), default=canvas.left + _GAP)
    stated = read_layout(arrangement) if arrangement else Layout()
    added: list[Wire] = []
    for entry in empty:
        extent = _stated(stated, str(entry[GROUPING_ID_KEY]))
        if extent is None:
            extent = Extent(left, top, left + _WIDTH, top + _HEIGHT)
            left = extent.right + _GAP
        added.append(_box(entry, extent))
        canvas = Extent(
            min(canvas.left, extent.left - _GAP), min(canvas.top, extent.top - _GAP),
            max(canvas.right, extent.right + _GAP), max(canvas.bottom, extent.bottom + _GAP),
        )
    return {**geometry, "canvas": _as_wire(canvas), "boxes": [*drawn_boxes, *added]}
