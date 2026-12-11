"""A relation's label set over an element, or across a box's border, is something the picture's geometry decides.

A long label on a short line has no room beside it, and it was drawn across the two elements the line joins;
nothing reported it. Stated over pictures built here as values, each with the nearest thing that is not the
defect: a label set right under an element, and one lying wholly inside a box.
"""

from __future__ import annotations

from dataclasses import replace

from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.picture_checks import check_picture
from src.domain.diagrams.layout.picture_findings import PictureDefect
from src.domain.diagrams.layout.rendered_picture import (
    DrawnBox,
    DrawnElement,
    DrawnRelation,
    MeasuredWord,
    RenderedPicture,
)

_A = DrawnElement(alias="A", extent=Extent(0, 0, 100, 40), inside=None)
_B = DrawnElement(alias="B", extent=Extent(0, 100, 100, 140), inside=None)
_LINE = DrawnRelation(
    ends=("A", "B"), line_type="dependency", path=(Point(50, 40), Point(50, 100)),
    course=(Point(50, 40), Point(50, 100)),
)


def _labelled(*lines: tuple[float, float, float]) -> DrawnRelation:
    """The line, labelled with one run of text per (left, baseline, width)."""
    return replace(_LINE, words=tuple(MeasuredWord("words", Point(left, base), width) for left, base, width in lines))


def _found(relation: DrawnRelation, *boxes: DrawnBox) -> list[tuple[str, ...]]:
    picture = RenderedPicture(
        canvas=Extent(0, 0, 600, 600), elements={"A": _A, "B": _B}, boxes={box.alias: box for box in boxes},
        relations=(relation,),
    )
    return [finding.shapes for finding in check_picture(picture).of(PictureDefect.LABEL_OVER_SHAPE)]


def test_a_label_set_over_the_elements_its_line_joins_is_found_once_for_each() -> None:
    across_both = _labelled((60, 30, 200), (60, 44, 200), (60, 114, 200))

    assert _found(across_both) == [("A", "B", "A"), ("A", "B", "B")]


def test_a_label_set_beside_its_line_between_the_two_is_not() -> None:
    assert _found(_labelled((60, 66, 200), (60, 80, 200))) == []


def test_a_label_set_right_under_an_element_is_not_over_it() -> None:
    """A line's rectangle is taller than its letters: one starting at the element's lower edge shares a few
    units of height with it."""
    assert _found(_labelled((60, 54, 200))) == []


def test_a_line_of_the_label_that_passes_beside_an_element_is_not_over_it() -> None:
    """Read line by line: a short second line beside the element does not make the rectangle round both
    lines the label."""
    assert _found(_labelled((120, 30, 200), (120, 110, 200))) == []


def test_a_label_across_the_border_of_a_box_is_found_and_one_inside_the_box_is_not() -> None:
    label = _labelled((60, 66, 200), (60, 80, 200))
    narrow = DrawnBox(alias="G", extent=Extent(-10, -10, 150, 150), inside=None)
    wide = DrawnBox(alias="G", extent=Extent(-10, -10, 400, 150), inside=None)

    assert _found(label, narrow) == [("A", "B", "G")]
    assert _found(label, wide) == []


def test_a_relation_with_no_label_is_not_asked_about() -> None:
    assert _found(_LINE) == []
