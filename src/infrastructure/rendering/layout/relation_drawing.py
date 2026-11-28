"""One relation drawn along the course a layout gives it: its line, its end decorations, its label.

The line is a rounded orthogonal polyline. Its stroke — colour, weight, dashes — is the one PlantUML
drew, and so are the decorations, placed at the new ends by `relation_decorations`. The group keeps
every attribute it had, so whatever identifies a relation on a rendered picture identifies it here.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from xml.etree.ElementTree import Element

from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.rendered_picture import DrawnRelation
from src.infrastructure.rendering.layout._svg_relations import RelationMarkup, middle_of
from src.infrastructure.rendering.layout.arrangement import ArrangedRelation, label_extent
from src.infrastructure.rendering.layout.end_texts import Shift, end_box_shift, end_text_shift
from src.infrastructure.rendering.layout.relation_decorations import (
    frame_as_drawn,
    frame_at_end,
    placed_decorations,
    stopping_short,
)
from src.infrastructure.rendering.layout.svg_markup import Motion, drawn_extent, moved
from src.infrastructure.rendering.layout.svg_path_data import written_number

#: How round a bend is drawn.
_BEND_RADIUS = 6.0

#: Below this a bend is drawn sharp: there is no room for a curve worth drawing.
_SHARP_BELOW = 0.5

#: How much of each run is left straight between two rounded bends, so the line reads back as runs
#: and bends (`route_quality.square_course`): two curves meeting would read back as a slant.
_STRAIGHT_LEFT = 1.0

_A_RUN = 2


def _at(point: Point) -> str:
    return f"{written_number(point.x)},{written_number(point.y)}"


def _towards(start: Point, end: Point, distance: float) -> Point:
    length = start.distance_to(end)
    return Point(start.x + (end.x - start.x) / length * distance, start.y + (end.y - start.y) / length * distance)


def rounded_path(course: Sequence[Point]) -> str:
    """The path data of a line through *course* with each bend rounded as far as its two runs allow."""
    written = [f"M{_at(course[0])}"]
    for before, bend, after in zip(course, course[1:], course[2:], strict=False):
        into, out_of = before.distance_to(bend), bend.distance_to(after)
        radius = min(_BEND_RADIUS, (into - _STRAIGHT_LEFT) / 2, (out_of - _STRAIGHT_LEFT) / 2)
        if radius < _SHARP_BELOW:
            written.append(f"L{_at(bend)}")
            continue
        written.append(f"L{_at(_towards(bend, before, radius))} Q{_at(bend)} {_at(_towards(bend, after, radius))}")
    written.append(f"L{_at(course[-1])}")
    return " ".join(written)


def drawn_relation(
    markup: RelationMarkup, drawn: DrawnRelation, arranged: ArrangedRelation, drawn_ends: tuple[Extent, Extent]
) -> Element:
    """The group that draws one relation along *arranged*'s course.

    *drawn* is the relation as PlantUML drew it and *drawn_ends* where its two ends sat then: the
    frames its decorations were drawn in are taken from those.
    """
    if len(arranged.course) < _A_RUN:
        return copy.deepcopy(markup.group)
    course, backwards = arranged.course, arranged.course[::-1]
    first_as_drawn = frame_as_drawn(drawn.first_marks, drawn.course[::-1], drawn_ends[0])
    second_as_drawn = frame_as_drawn(drawn.second_marks, drawn.course, drawn_ends[1])

    group = Element(markup.group.tag, dict(markup.group.attrib))
    line = copy.deepcopy(markup.line)
    line.set("d", rounded_path(stopping_short(course, first_as_drawn.gap, second_as_drawn.gap)))
    group.append(line)
    group.extend(placed_decorations(markup.first_marks, first_as_drawn, frame_at_end(backwards, first_as_drawn.gap)))
    group.extend(placed_decorations(markup.second_marks, second_as_drawn, frame_at_end(course, second_as_drawn.gap)))

    was = label_extent(drawn.words)
    if was is not None and arranged.label_centre is not None:
        carried = Motion.shift(arranged.label_centre.x - was.centre.x, arranged.label_centre.y - was.centre.y)
        group.extend(moved(text, carried) for text in markup.texts)
    frames = ((first_as_drawn, frame_at_end(backwards, 0.0)), (second_as_drawn, frame_at_end(course, 0.0)))
    for boxed, (_drawn_at, wanted) in zip(markup.end_boxes, frames, strict=True):
        group.extend(_carried_together(boxed, lambda extent, at=wanted: end_box_shift(extent, at)))
    for texts, (drawn_at, wanted), offset in zip(markup.end_texts, frames, arranged.end_text_offsets, strict=True):
        group.extend(_carried_together(texts, lambda extent, was=drawn_at, at=wanted, by=offset: _offset(
            end_text_shift(extent, was, at), by)))
    if markup.remarks:
        before, after = middle_of(drawn.course), middle_of(course)
        group.extend(moved(part, Motion.shift(after.x - before.x, after.y - before.y)) for part in markup.remarks)
    return group


def _offset(shift: Shift, by: Point) -> Shift:
    return Shift(shift.dx + by.x, shift.dy + by.y)


def _carried_together(parts: Sequence[Element], shift_of: Callable[[Extent], Shift]) -> list[Element]:
    """*parts* moved as one piece, by the shift *shift_of* answers for the rectangle they occupy together."""
    extents = [extent for part in parts if (extent := drawn_extent(part)) is not None]
    if not extents:
        return [copy.deepcopy(part) for part in parts]
    shift = shift_of(Extent(
        min(one.left for one in extents), min(one.top for one in extents),
        max(one.right for one in extents), max(one.bottom for one in extents),
    ))
    return [moved(part, Motion.shift(shift.dx, shift.dy)) for part in parts]
