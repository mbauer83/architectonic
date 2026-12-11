"""What a rendered picture's checks find: the defects, a finding, the report — and the one judgement of
two shapes being drawn over each other that the checks share.

Apart from the checks themselves (`picture_checks`, `picture_label_checks`) so that each can say what it
finds in the same words without one importing the other.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from src.domain.diagrams.layout.geometry import Extent

#: How much two shapes must share, in each direction, before they count as drawn over each other.
#: Shapes that share a border, or whose strokes touch, share less.
OVERLAP_MARGIN = 1.0


class PictureDefect(StrEnum):
    """The four things a picture's geometry decides, in a reviewer's words."""

    RELATION_THROUGH_ELEMENT = "a relation drawn through an element it does not join"
    SHAPES_OVERLAP = "two shapes drawn over each other"
    LABEL_WIDER_THAN_SHAPE = "a label wider than its shape"
    BOX_OVER_NON_MEMBER = "a box drawn over a shape that is not inside it"
    RELATION_THROUGH_TEXT = "a relation drawn through text"
    BEND_AT_AN_END = "a relation that bends inside or right behind the decoration at one of its ends"
    RUNS_ALONG = "a relation running along another line or a border"
    NARROW_CHANNEL = "a gap between two boxes too narrow for the lines that run along it"
    LEAVES_ITS_BOX = "a relation that leaves the smallest box holding both its ends"
    SLANTED = "a relation drawn with a run neither upright nor level"
    LABEL_OVER_SHAPE = "a relation's label drawn over an element or across a box's border"


#: The defects only a router answers for: the hard rules of `route_quality` and `text_clearance`.
#: Decided of every picture, and asked only of one whose lines a router drew — GraphViz draws curves
#: into cluster title bands as a matter of course, which no author can repair.
KEPT_BY_THE_ROUTER = frozenset({
    PictureDefect.RELATION_THROUGH_TEXT, PictureDefect.BEND_AT_AN_END, PictureDefect.RUNS_ALONG,
    PictureDefect.NARROW_CHANNEL, PictureDefect.LEAVES_ITS_BOX, PictureDefect.SLANTED,
})


@dataclass(frozen=True)
class PictureFinding:
    """One place the picture is decidably wrong, by the aliases of the shapes it concerns.

    For a relation drawn through an element, *shapes* is the relation's two ends and then the
    element; through text, its two ends and then what the text is of — a box or an element, the two
    ends of the relation it labels, or nothing for the diagram's title or legend. For a narrow gap,
    the two boxes, the one with the lower coordinate first. For a relation leaving its box, its two
    ends and then the box. For a relation's label over a shape, its two ends and then the element or
    the box. For the others it is the shapes themselves, the box first where one is a box.
    """

    defect: PictureDefect
    shapes: tuple[str, ...]
    #: For a narrow gap: how many lines run along it, and how many pixels wider it needs to be.
    lines: int = 0
    wider_by: int = 0


@dataclass(frozen=True)
class Detour:
    """How much longer than the straight line between its ends one relation is drawn."""

    ends: tuple[str, str]
    ratio: float


@dataclass(frozen=True)
class PictureReport:
    """What the geometry decides about one picture, and what it only counts."""

    findings: tuple[PictureFinding, ...]
    #: How many times two relations' lines pass through each other. Advisory.
    crossings: int
    #: The relation drawn least directly, or None where no relation joins two apart shapes. Advisory.
    worst_detour: Detour | None
    #: Jogs shorter than a readable segment, over every relation. Advisory: a soft rule.
    jogs: int = 0
    #: Pairs of end decorations drawn over each other. Advisory: a soft rule.
    heads_together: int = 0

    def of(self, defect: PictureDefect) -> tuple[PictureFinding, ...]:
        return tuple(finding for finding in self.findings if finding.defect is defect)


def are_drawn_over_each_other(first: Extent, second: Extent) -> bool:
    shared = first.overlap_with(second)
    return shared is not None and shared.width > OVERLAP_MARGIN and shared.height > OVERLAP_MARGIN
