"""What a diagram's rendered picture gets wrong that its body cannot show (W370–W374, W380–W386).

The syntax check already renders every diagram to find out whether PlantUML accepts it, and threw
the picture away. This reads that picture before it goes, so the checks cost a parse and no render:

* **W371** — a relation drawn through an element it does not join;
* **W372** — two shapes drawn over each other;
* **W373** — a label wider than the shape it labels;
* **W374** — a box drawn over a shape that is not inside it;
* **W383** — a laid-out diagram whose layout leaves a relation no route that keeps the hard rules.
  The router never draws one through something instead: the relation is drawn as one straight line,
  every position kept, and the finding names it with what its ends are placed over;
* **W389** — a laid-out diagram whose layout could not be applied at all, because the picture it is
  applied to could not be read or holds a drawing that cannot be placed again. The picture is
  PlantUML's own, and the finding says what stood in the way;
* **W380** — a relation drawn through text: a label, a box's title band, the diagram's title or
  legend. Only on a picture drawn from a stated layout, where the router owns every line and keeps
  them out of text. GraphViz does not: measured when the rule was written, 33 of the 45 pictures
  PlantUML lays out for this project's own model run a line into a cluster's title band, which no
  author can repair;
* **W381** — a relation that bends inside or right behind the decoration at one of its ends;
* **W382** — a relation running along another line, or along the border of an element or a box.
  With W380 these are the hard rules of `route_quality`, what a reader needs to follow a line end to
  end, and like it are reported only of a picture drawn from a stated layout: GraphViz draws curves,
  which neither describes. Its soft rules — a jog, two decorations together — are advisory counts;
* **W384** — a gap between two boxes too narrow for the lines the router lays along it, naming the
  two boxes and how much wider the gap needs to be. A first layout is written down as PlantUML drew
  it, keeping its lines; this reports a gap too narrow for the lines routed along it once something
  moved. Only of a picture drawn from a stated layout, like W380–W382;
* **W385** — a relation drawn outside the smallest box holding both its ends. The router keeps two
  members of a box inside it and leaves only where no route inside exists; this reports that, and a
  stated route that leaves;
* **W386** — a relation drawn with a slanted run. The router draws upright and level runs only, so
  this is a drawing that does not read back as its course;
* **W391** — a relation's label drawn over an element, or across the border of a box. Asked of every
  picture: a long label on a short line has no room beside it, and whoever placed it — the layout
  engine, or a stated layout that leaves less room than the label needs — set it over what the line
  joins. A shorter label, or more room between the two ends, puts it right;
* **W370** — the picture stated the kind this project reads and could not be read, so none of the
  four were decided. Reported rather than passed over, because a check that silently stopped
  examining pictures looks exactly like a repository of clean ones.

**Warnings, and why not errors.** The layout engine places the shapes, not the author, so a write
refused over where GraphViz put a line would be a write the author cannot always repair. Measured
when the rule was written: none of the four occurs in any picture PlantUML lays out for this
project's own model. They are for the pictures that do go wrong, and for a layout an author states.

**Crossings and the worst detour are not findings.** They are counted and carried in the `details`
of whatever this reports, to point the eye. A diagram that only crosses lines reports nothing: the
verifier knows two severities, and a warning on every dense view is a warning nobody reads.

One finding per kind per diagram, naming the first few places and counting the rest, so a picture
with a dozen overlaps reads as one statement about that picture rather than a dozen about its parts.

A diagram that states a layout is judged on the picture drawn from it, not on PlantUML's: the rule is
told what is drawn for each source (`drawn`), and a laid-out picture is composed before it is read.

The rules of a stated layout are `_verifier_rules_layout` (E370–E373, W375–W379); E374 is a diagram's stated
rendering options (`_verifier_rules_rendering_options`); E375–E379 are free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from src.application.verification.artifact_verifier_types import Issue, Severity
from src.domain.diagrams.layout.box_aliases import BoxKind
from src.domain.diagrams.layout.picture_checks import check_picture
from src.domain.diagrams.layout.picture_findings import KEPT_BY_THE_ROUTER, PictureDefect, PictureFinding, PictureReport
from src.domain.diagrams.layout.relation_without_route import RelationWithoutRoute, said_of
from src.domain.diagrams.layout.rendered_picture import NotReadable, RenderedPicture

PictureReader = Callable[[str], RenderedPicture | NotReadable]

#: How many places a message names before it counts the rest. All of them are in `details`.
_NAMED_IN_MESSAGE = 3

#: How much of a shape's label a message quotes. A note's label is its whole text, and a message that
#: quoted three of them was most of a verification answer; a longer label is cut here, saying so, and
#: named by its alias, which is what finds it in the diagram.
LABEL_CHARACTERS_QUOTED = 60

UNREAD_PICTURE_CODE = "W370"

_CODE_OF: Mapping[PictureDefect, str] = {
    PictureDefect.RELATION_THROUGH_ELEMENT: "W371",
    PictureDefect.SHAPES_OVERLAP: "W372",
    PictureDefect.LABEL_WIDER_THAN_SHAPE: "W373",
    PictureDefect.BOX_OVER_NON_MEMBER: "W374",
    PictureDefect.RELATION_THROUGH_TEXT: "W380",
    PictureDefect.BEND_AT_AN_END: "W381",
    PictureDefect.RUNS_ALONG: "W382",
    PictureDefect.NARROW_CHANNEL: "W384",
    PictureDefect.LEAVES_ITS_BOX: "W385",
    PictureDefect.SLANTED: "W386",
    PictureDefect.LABEL_OVER_SHAPE: "W391",
}


#: What is drawn for a source, given the picture PlantUML rendered for it and where the source is:
#: the picture itself, or one composed from the layout the source states — and whether it was.
@dataclass(frozen=True)
class DrawnForSource:
    """The picture drawn for a source and whether it is drawn from a layout; the relations its layout
    leaves no route for, drawn straight; and what stood in the way of a layout that was not applied —
    which is why such a picture is PlantUML's own."""

    svg: str
    laid_out: bool = False
    without_route: tuple[RelationWithoutRoute, ...] = ()
    layout_not_applied: str = ""


DrawnPicture = Callable[[str, str], DrawnForSource]


def as_plantuml_drew_it(svg: str, _loc: str) -> DrawnForSource:
    return DrawnForSource(svg)


#: A laid-out diagram whose layout leaves a relation no route that keeps the hard rules.
NO_ROUTE_CODE = "W383"

#: A laid-out diagram whose layout was not applied at all.
LAYOUT_NOT_APPLIED_CODE = "W389"


class RenderedPictureChecks(Protocol):
    """What the syntax check hands a rendered picture to, while it still has it."""

    def check(self, svg: str, loc: str) -> list[Issue]: ...


def _called(picture: RenderedPicture, alias: str) -> str:
    """What a shape is called on the picture; its alias where it carries no label, as a junction does."""
    label = " ".join(picture.label_of(alias).split())
    if not label:
        return f"the unlabelled shape {alias}"
    if len(label) <= LABEL_CHARACTERS_QUOTED:
        return f"«{label}»"
    return (
        f"«{label[:LABEL_CHARACTERS_QUOTED].rstrip()}…» "
        f"(the first {LABEL_CHARACTERS_QUOTED} of the {len(label)} characters on the shape {alias})"
    )


def _place(picture: RenderedPicture, finding: PictureFinding) -> str:
    names = [_called(picture, alias) for alias in finding.shapes]
    if finding.defect is PictureDefect.RELATION_THROUGH_ELEMENT:
        return f"the relation between {names[0]} and {names[1]} through {names[2]}"
    if finding.defect is PictureDefect.LABEL_WIDER_THAN_SHAPE:
        return names[0]
    if finding.defect is PictureDefect.BOX_OVER_NON_MEMBER:
        return f"the box {names[0]} over {names[1]}"
    if finding.defect is PictureDefect.RELATION_THROUGH_TEXT:
        whose = (
            "the diagram's title or legend" if len(names) == 2  # noqa: PLR2004 — the two ends alone
            else f"the label of the relation between {names[2]} and {names[3]}" if len(names) == 4  # noqa: PLR2004
            else f"the text of {names[2]}"
        )
        return f"the relation between {names[0]} and {names[1]} through {whose}"
    if finding.defect is PictureDefect.LABEL_OVER_SHAPE:
        return f"the label of the relation between {names[0]} and {names[1]} over {names[2]}"
    if finding.defect is PictureDefect.LEAVES_ITS_BOX:
        return f"the relation between {names[0]} and {names[1]}, drawn outside {names[2]}"
    if finding.defect is PictureDefect.NARROW_CHANNEL:
        return (
            f"the gap between {names[0]} and {names[1]}, which {finding.lines} line(s) run along "
            f"and needs to be {finding.wider_by} px wider"
        )
    if finding.defect in (PictureDefect.BEND_AT_AN_END, PictureDefect.RUNS_ALONG, PictureDefect.SLANTED):
        return f"the relation between {names[0]} and {names[1]}"
    return f"{names[0]} and {names[1]}"


def _advisory(report: PictureReport) -> dict[str, object]:
    detour = report.worst_detour
    return {
        "crossings": report.crossings,
        "jogs": report.jogs,
        "heads_together": report.heads_together,
        "worst_detour": None
        if detour is None
        else {"between": list(detour.ends), "times_the_direct_line": round(detour.ratio, 2)},
    }


def _computed_boxes(picture: RenderedPicture, found: Sequence[PictureFinding]) -> list[str]:
    """The boxes *found* names that the renderer computed — a layer's, a type's — in the order named.

    Nobody placed such a box: it is fitted round what it holds, so a finding against it cannot be acted on
    by moving or sizing it, and a finding that does not say so reads as a fault in a place the author
    never stated.
    """
    named = dict.fromkeys(alias for finding in found for alias in finding.shapes)
    return [
        alias for alias in named
        if (box := picture.boxes.get(alias)) is not None
        and box.kind(element_aliases=picture.elements) in (BoxKind.DOMAIN, BoxKind.TYPE)
    ]


def _said_of_computed(picture: RenderedPicture, computed: Sequence[str]) -> str:
    if not computed:
        return ""
    names = ", ".join(_called(picture, alias) for alias in computed)
    one = len(computed) == 1
    return (
        f" {names} {'is a box' if one else 'are boxes'} drawn automatically and fitted round what "
        f"{'it holds' if one else 'they hold'}: {'it has' if one else 'they have'} no place of "
        f"{'its' if one else 'their'} own to change. Move the elements inside, or make the boxes of that kind "
        "the diagram's own (a rendering option of the diagram type) and place them."
    )


def _issue(
    picture: RenderedPicture, report: PictureReport, defect: PictureDefect, found: Sequence[PictureFinding], loc: str
) -> Issue:
    places = [_place(picture, finding) for finding in found]
    named = "; ".join(places[:_NAMED_IN_MESSAGE])
    rest = len(places) - _NAMED_IN_MESSAGE
    computed = _computed_boxes(picture, found)
    return Issue(
        Severity.WARNING,
        _CODE_OF[defect],
        f"The rendered picture has {defect.value}, {len(places)} time(s): {named}"
        + (f"; and {rest} more" if rest > 0 else "")
        + "."
        + _said_of_computed(picture, computed),
        loc,
        details={
            **({"computed_boxes": computed} if computed else {}),
            "places": [
                {"shapes": list(finding.shapes), "described": place}
                | ({"lines": finding.lines, "wider_by": finding.wider_by} if finding.wider_by else {})
                for finding, place in zip(found, places, strict=True)
            ],
            "advisory": _advisory(report),
        },
    )


#: The defects that are a relation's line, by the relation's two ends first.
_OF_A_LINE = frozenset({
    PictureDefect.RELATION_THROUGH_ELEMENT, PictureDefect.RELATION_THROUGH_TEXT, PictureDefect.BEND_AT_AN_END,
    PictureDefect.RUNS_ALONG, PictureDefect.LEAVES_ITS_BOX, PictureDefect.SLANTED,
})


def picture_issues(
    picture: RenderedPicture, loc: str, *, laid_out: bool = False, without_route: Collection[tuple[str, str]] = (),
) -> list[Issue]:
    """One warning per kind of defect the geometry of *picture* decides, and is reported of it.

    A relation in *without_route* (by its ends' aliases) is drawn straight for want of a route, which
    W383 says once: what its line then runs through is not said again, defect by defect.
    """
    report = check_picture(picture)
    straight = {frozenset(ends) for ends in without_route}
    return [
        _issue(picture, report, defect, found, loc)
        for defect in PictureDefect
        if (laid_out or defect not in KEPT_BY_THE_ROUTER) and (found := tuple(
            finding for finding in report.of(defect)
            if defect not in _OF_A_LINE or frozenset(finding.shapes[:2]) not in straight
        ))
    ]


@dataclass(frozen=True)
class RenderedPictureRule:
    """Reads a rendered picture through *read* and reports what its geometry decides.

    The reader is given rather than imported: reading a renderer's SVG is infrastructure, and the
    verifier's composition root is what joins the two.
    """

    read: PictureReader
    drawn: DrawnPicture = as_plantuml_drew_it

    def check(self, svg: str, loc: str) -> list[Issue]:
        drawn = self.drawn(svg, loc)
        no_route = [
            Issue(
                Severity.WARNING, NO_ROUTE_CODE, said_of(drawn.without_route), loc,
                details={
                    "relations": [one.between for one in drawn.without_route],
                    "placed_over": [list(pair) for one in drawn.without_route for pair in one.placed_over],
                },
            )
        ] if drawn.without_route else []
        if drawn.layout_not_applied:
            no_route.append(Issue(
                Severity.WARNING, LAYOUT_NOT_APPLIED_CODE,
                "The layout could not be applied, so the diagram is drawn in its automatic arrangement and no "
                f"position it states is used: {drawn.layout_not_applied}.",
                loc,
            ))
        picture = self.read(drawn.svg)
        if isinstance(picture, RenderedPicture):
            straight = [one.ends for one in drawn.without_route]
            return [*no_route, *picture_issues(picture, loc, laid_out=drawn.laid_out, without_route=straight)]
        if not picture.stated_the_kind_read:
            return no_route
        return [
            *no_route,
            Issue(
                Severity.WARNING,
                UNREAD_PICTURE_CODE,
                f"The rendered picture could not be read, so its geometry was not checked: it holds {picture.met}.",
                loc,
            )
        ]
