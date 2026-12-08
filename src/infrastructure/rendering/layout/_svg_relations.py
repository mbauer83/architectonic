"""One relation of a rendered picture: the two shapes it joins, its line, its end marks, its label.

**What the picture knows about direction, and what it does not.** PlantUML names a link's two ends
and draws a decoration at either, both or neither. Which end a relation *starts* from is not in the
picture: `A *-- B` and `B <-- A` each put one mark at one end, and the layout engine is free to
draw a link from its second end to its first. So a relation is read as the pair of ends the
renderer names, with its line turned to run from the first to the second and each mark filed under
the end it sits at. Joining that to the model's source and target belongs to whoever holds the
diagram's connections.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from xml.etree.ElementTree import Element  # the type only; input is parsed by defusedxml

from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.rendered_picture import DrawnRelation, EndMark, MeasuredWord
from src.domain.diagrams.layout.text_clearance import ABOVE_BASELINE, BELOW_BASELINE, text_extent
from src.infrastructure.rendering.layout._svg_drawing import (
    OUTLINE_TAGS,
    Unreadable,
    end_mark,
    measured_words,
    outline_extent,
    path_course,
    stroke_dashes,
    tag_of,
)


class RelationText(StrEnum):
    """Whether loose link text can belong to a relation's ends."""

    LABEL_AND_ENDS = "label-and-ends"
    LABEL_ONLY = "label-only"


@dataclass(frozen=True)
class RelationMarkup:
    """The markup one relation is drawn with, told apart the way its reading tells it apart.

    For whoever draws the relation again somewhere else: the group that names it, its own line, the
    decorations at each end — filed under the same end as the reading files their marks — its label, the
    text and the boxed qualifier at each end, and a note set on the line, each carried as one piece.
    """

    group: Element
    line: Element
    first_marks: tuple[Element, ...]
    second_marks: tuple[Element, ...]
    #: The label's runs of text.
    texts: tuple[Element, ...]
    #: The runs of text set beside each end: first end, then second.
    end_texts: tuple[tuple[Element, ...], tuple[Element, ...]] = ((), ())
    #: A box drawn on each end with its text inside — a qualifier: first end, then second.
    end_boxes: tuple[tuple[Element, ...], tuple[Element, ...]] = ((), ())
    #: A note set on the line, its outline and its text, carried with the line's middle.
    remarks: tuple[Element, ...] = ()

    @property
    def every_text(self) -> tuple[Element, ...]:
        """The label's text and the text beside each end, in that order."""
        return (*self.texts, *self.end_texts[0], *self.end_texts[1])


def _end_alias(group_id: str | None, alias_by_group_id: Mapping[str, str]) -> str:
    """The alias of the shape drawn in the group *group_id* names."""
    alias = alias_by_group_id.get(group_id) if group_id is not None else None
    if alias is None:
        raise Unreadable(f"a relation ending at {group_id!r}, which no drawn shape carries")
    return alias


def _end_aliases(group: Element, alias_by_group_id: Mapping[str, str]) -> tuple[str, str]:
    """A link's two ends, each named by the `id` of the group it is drawn in."""
    return (
        _end_alias(group.get("data-entity-1"), alias_by_group_id),
        _end_alias(group.get("data-entity-2"), alias_by_group_id),
    )


def _the_line(group: Element) -> Element:
    """The relation's own line: the one path PlantUML gives an `id`."""
    lines = [child for child in group if tag_of(child) == "path" and child.get("id")]
    if len(lines) != 1:
        raise Unreadable(f"a relation drawn with {len(lines)} lines of its own")
    return lines[0]


def _runs_second_to_first(course: tuple[Point, ...], first: Extent, second: Extent) -> bool:
    """Whether the line was drawn starting at the second end, which the layout engine may do."""
    as_named = first.distance_to(course[0]) + second.distance_to(course[-1])
    turned = second.distance_to(course[0]) + first.distance_to(course[-1])
    return turned < as_named


def _mark_centre(mark: EndMark) -> Point:
    extent = Extent.around(mark.outline)
    if extent is None:
        raise Unreadable("a relation decoration that draws nothing")
    return extent.centre


#: How close to the end of its line a boxed text has to be to sit on that end (a qualifier) rather than
#: beside the line (a note on it).
_ON_THE_END = 3.0


def _text_box(text: Element) -> Extent | None:
    return text_extent(measured_words([text]))


def middle_of(course: tuple[Point, ...]) -> Point:
    """The point halfway along *course*, by length."""
    runs = [(start, end, start.distance_to(end)) for start, end in zip(course, course[1:], strict=False)]
    left = sum(length for _start, _end, length in runs) / 2
    for start, end, length in runs:
        if length >= left and length > 0:
            share = left / length
            return Point(start.x + (end.x - start.x) * share, start.y + (end.y - start.y) * share)
        left -= length
    return course[-1]


@dataclass
class _Sorted:
    """A relation group's drawing, sorted into what it is: marks, boxed texts, notes, loose texts."""

    marks: list[Element]
    boxes: tuple[list[Element], list[Element]]
    remarks: list[Element]
    texts: list[Element]


def _sorted_drawing(group: Element, line: Element, course: tuple[Point, ...]) -> _Sorted:
    """The group's drawing besides its line. An outline round a text is a box: on an end it is that end's
    qualifier, elsewhere a note on the line, with any outline it holds (its folded corner)."""
    outlines: list[Element] = []
    texts: list[Element] = []
    for child in group:
        if child is line:
            continue
        tag = tag_of(child)
        if tag == "text":
            texts.append(child)
        elif tag in OUTLINE_TAGS or tag == "line":
            outlines.append(child)
        else:
            raise Unreadable(f"a <{tag}> inside a relation")
    placed = {id(text): box for text in texts if (box := _text_box(text)) is not None}
    sorted_ = _Sorted([], ([], []), [], [])
    held: set[int] = set()
    framed = [(outline, outline_extent(outline)) for outline in outlines if tag_of(outline) != "line"]
    for outline, extent in framed:
        inside = [text for text in texts if id(text) in placed and extent.encloses(placed[id(text)], slack=1.0)]
        if not inside:
            continue
        reach = (extent.distance_to(course[0]), extent.distance_to(course[-1]))
        on_end = 0 if reach[0] <= _ON_THE_END and reach[0] <= reach[1] else 1 if reach[1] <= _ON_THE_END else None
        target = sorted_.remarks if on_end is None else sorted_.boxes[on_end]
        target.extend((outline, *inside))
        held.update(id(element) for element in (outline, *inside))
        if on_end is None:
            corners = [other for other, inner in framed if id(other) not in held and extent.encloses(inner, slack=1.0)]
            target.extend(corners)
            held.update(id(corner) for corner in corners)
    sorted_.marks = [outline for outline in outlines if id(outline) not in held]
    sorted_.texts = [text for text in texts if id(text) not in held]
    return sorted_


#: How far apart two words on one line of a block may be set: one space, with room for rounding.
_ONE_SPACE = 6.0

#: The height of one line of text, baseline to baseline at its tightest, in the renderer's label font.
_LINE = ABOVE_BASELINE + BELOW_BASELINE


def _continues(block: list[MeasuredWord], word: MeasuredWord) -> bool:
    """Whether *word* is set as the next word of *block*: after its last word on the same baseline, or
    on the next line down, under the block's words."""
    last = block[-1]
    if abs(word.start.y - last.start.y) <= 1.0:
        return 0.0 <= word.start.x - last.end_x <= _ONE_SPACE
    below = word.start.y - last.start.y
    left, right = min(one.start.x for one in block), max(one.end_x for one in block)
    return _LINE / 2 < below <= _LINE * 1.5 and word.start.x < right and word.end_x > left


def _blocks(texts: list[Element]) -> list[list[Element]]:
    """The runs of text in drawing order, gathered into blocks: each run continues the block before it
    where it is set as its next word — on the same line, or the next one. A run that draws nothing
    (the space between two words) continues whatever block it is drawn in."""
    blocks: list[tuple[list[Element], list[MeasuredWord]]] = []
    for text in texts:
        words = measured_words([text])
        if blocks and (not words or not blocks[-1][1] or _continues(blocks[-1][1], words[0])):
            blocks[-1][0].append(text)
            blocks[-1][1].extend(words)
        else:
            blocks.append(([text], list(words)))
    return [runs for runs, _words in blocks]


def _end_of(text: Element, course: tuple[Point, ...], middle: Point) -> int | None:
    """The end a loose run of text is set at — 0 the first, 1 the second — or None where it is the label: the
    one of the line's two ends and its middle the run sits nearest."""
    box = _text_box(text)
    if box is None:
        return None
    first, second, along = box.distance_to(course[0]), box.distance_to(course[-1]), box.distance_to(middle)
    if along <= min(first, second):
        return None
    return 0 if first <= second else 1


def _end_of_block(block: list[Element], course: tuple[Point, ...], middle: Point) -> int | None:
    """The end a block of text is set at, or None where it is the label: an end only where every run in
    it that draws something sits nearest that end. A label is one text however many lines it takes,
    and a long one beside a short line reaches nearer an end with some of its words than with others."""
    ends = {_end_of(text, course, middle) for text in block if _text_box(text) is not None}
    return ends.pop() if len(ends) == 1 else None


def read_relation(
    group: Element,
    *,
    alias_by_group_id: Mapping[str, str],
    extent_by_alias: Mapping[str, Extent],
    relation_text: RelationText,
) -> tuple[DrawnRelation, RelationMarkup]:
    """The relation drawn in *group*, and the markup that draws it. Raises `Unreadable`.

    A block of text — runs set beside each other, word by word and line by line — is the label, or the text
    at one end — a multiplicity, a role name — by which of the line's middle and its two ends its runs are
    set nearest: PlantUML sets end texts beside their ends and the label along the line, and says nothing
    else of which is which. A label is never split: a block is an end's only where all its runs say so.
    """
    first, second = _end_aliases(group, alias_by_group_id)
    line_type = group.get("data-link-type")
    if not line_type:
        raise Unreadable("a relation that does not state its line type")

    line = _the_line(group)
    path, course = path_course(line)
    if len(course) < 2:  # noqa: PLR2004 — a line has two ends
        raise Unreadable("a relation whose line is a single point")
    if _runs_second_to_first(course, extent_by_alias[first], extent_by_alias[second]):
        path, course = path[::-1], course[::-1]

    drawing = _sorted_drawing(group, line, course)
    first_marks: list[tuple[EndMark, Element]] = []
    second_marks: list[tuple[EndMark, Element]] = []
    for child in drawing.marks:
        mark = end_mark(child)
        centre = _mark_centre(mark)
        nearer_first = centre.distance_to(course[0]) <= centre.distance_to(course[-1])
        (first_marks if nearer_first else second_marks).append((mark, child))
    middle = middle_of(course)
    label: list[Element] = []
    at_ends: tuple[list[Element], list[Element]] = ([], [])
    for block in _blocks(drawing.texts):
        end = _end_of_block(block, course, middle) if relation_text is RelationText.LABEL_AND_ENDS else None
        (label if end is None else at_ends[end]).extend(block)

    drawn = DrawnRelation(
        ends=(first, second),
        line_type=line_type,
        path=path,
        course=course,
        first_marks=tuple(mark for mark, _element in first_marks),
        second_marks=tuple(mark for mark, _element in second_marks),
        words=measured_words(label),
        end_words=(measured_words(at_ends[0]), measured_words(at_ends[1])),
        dashes=stroke_dashes(line),
    )
    markup = RelationMarkup(
        group=group,
        line=line,
        first_marks=tuple(element for _mark, element in first_marks),
        second_marks=tuple(element for _mark, element in second_marks),
        texts=tuple(label),
        end_texts=(tuple(at_ends[0]), tuple(at_ends[1])),
        end_boxes=(tuple(drawing.boxes[0]), tuple(drawing.boxes[1])),
        remarks=tuple(drawing.remarks),
    )
    return drawn, markup
