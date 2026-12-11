"""A relation a layout leaves no route for: what is drawn of it instead, and what is said about it.

The router never draws a line through something to reach its end (`routing.router`). A layout that
leaves a relation no route used to cost the whole layout: the picture was drawn in its automatic
arrangement, and the warning listed relations without the placement that closed their way. Every
position a layout states can be applied, so they are: the relation alone is drawn differently — one
straight line between its ends, which reads as what it is — and named with what its ends are placed
over, which is nearly always the cause.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from src.domain.diagrams.layout.geometry import Extent, Point

#: Why an element placed inside another's rectangle is over it and not in it.
HELD_ONLY_BY_A_RELATION = (
    "One element is drawn inside another only where the diagram draws the relation that makes it a part of "
    "the other; without that relation, place them apart."
)


@dataclass(frozen=True)
class RelationWithoutRoute:
    """One relation no route reaches, by its ends' aliases and by what they are called on the picture."""

    ends: tuple[str, str]
    called: tuple[str, str]
    #: What an end is called, and what it is placed over that does not hold it; a pair per overlap.
    placed_over: tuple[tuple[str, str], ...] = ()

    @property
    def between(self) -> str:
        return f"{self.called[0]} and {self.called[1]}"

    def said(self) -> str:
        """The relation and what closes its way, as a clause that follows "the relation between"."""
        if not self.placed_over:
            return f"{self.between} (what is placed between and around them leaves no way through)"
        over = "; ".join(f"{end} is placed over {other}, which does not hold it" for end, other in self.placed_over)
        return f"{self.between} ({over})"


def said_of(relations: Sequence[RelationWithoutRoute]) -> str:
    """What a reader is told of *relations*: each one, its cause, and what was drawn instead."""
    told = (
        "The layout leaves no route that keeps every rule for the relation between "
        + "; between ".join(one.said() for one in relations)
        + ". Every position the layout states is kept, and each of these relations is drawn as one straight line."
    )
    return f"{told} {HELD_ONLY_BY_A_RELATION}" if any(one.placed_over for one in relations) else told


def _leaving(extent: Extent, towards: Point) -> Point:
    """Where the straight line from *extent*'s middle towards *towards* leaves its border."""
    centre = extent.centre
    dx, dy = towards.x - centre.x, towards.y - centre.y
    reach = max(
        abs(dx) / (extent.width / 2) if extent.width else 0.0,
        abs(dy) / (extent.height / 2) if extent.height else 0.0,
    )
    return centre if reach <= 1.0 else Point(centre.x + dx / reach, centre.y + dy / reach)


def straight_between(first: Extent, second: Extent) -> tuple[Point, Point]:
    """One straight line from *first*'s border to *second*'s, along the line joining their middles.

    Two shapes over each other have no border-to-border line; theirs runs middle to middle, and between
    two shapes with one middle from corner to corner, so that a line is always two different points.
    """
    start, end = _leaving(first, second.centre), _leaving(second, first.centre)
    inside_each_other = first.holds(end) or second.holds(start)
    if inside_each_other or start == end:
        start, end = first.centre, second.centre
    if start == end:
        return Point(first.left, first.top), Point(second.right, second.bottom)
    return start, end
