"""The response contract for a canvas session's picture: a stored diagram with its unsaved part commands applied.

The canvas of a type whose order is its layout (sequence, activity) cannot move a shape and keep the picture: every
command changes what PlantUML draws. So it asks the server to apply the session's commands exactly as Save will
(`diagram_part_save.applied_parts`, the one application of them) and to draw the result, and reads its places from
that picture and that content — never from a second, client-side application of the rules.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import ConfigDict, Field

from src.infrastructure.rest.contracts.wire_shape import Closed


class DiagramPartFinding(Closed):
    """One rule the session's content breaks or is advised about, as the type's checks state it."""

    code: str
    severity: Literal["error", "warning", "advice"]
    subjects: list[str]
    message: str
    #: Whether the stored diagram already gave this finding: such a finding never blocks Save (Q3).
    stored: bool


class DiagramPartRefusal(Closed):
    """The first command the type's rules refuse, by its position in the session, and why."""

    command: int
    op: str
    code: str
    message: str
    subjects: list[str]


class DiagramPartCandidateJudgement(Closed):
    """A candidate step judged on top of the session, under the key it was asked by (AC-17)."""

    key: str
    #: Whether the type's rules refuse it outright.
    refused: bool
    #: What it would add to the session's findings: a target making a loop the drawing cannot express is a W049.
    findings: list[DiagramPartFinding]


class DiagramPictureExtent(Closed):
    """A rectangle of the session's picture, in its own units."""

    left: float
    top: float
    right: float
    bottom: float


class DiagramLinePort(Closed):
    side: Literal["top", "right", "bottom", "left"]
    at: float


class DiagramLineLabel(Closed):
    at: float
    dx: int
    dy: int


class DiagramLineEndText(Closed):
    dx: int
    dy: int


class DiagramLineRoute(Closed):
    """The route the layout states for a line, as the layout block writes one; each part null where it states none."""

    model_config = ConfigDict(populate_by_name=True)

    from_: DiagramLinePort | None = Field(default=None, alias="from")
    to: DiagramLinePort | None = None
    via: list[tuple[int, int]] | None = None
    label: DiagramLineLabel | None = None
    from_text: DiagramLineEndText | None = None
    to_text: DiagramLineEndText | None = None


class DiagramLayoutBreach(Closed):
    """One place the session's picture breaks a layout rule (CC-L3, *Check layout*)."""

    #: The rule broken, in a reviewer's words ("a relation drawn through text").
    defect: str
    #: The records whose shapes it concerns (a card, a package), by id; for a shape no record draws (a note against
    #: a card), the record it belongs to.
    nodes: list[str]
    #: Where each shape it concerns that no record draws is, so the canvas can mark the note itself.
    areas: list[DiagramPictureExtent]


class DiagramPicturePoint(Closed):
    x: float
    y: float


class DiagramDrawnLine(Closed):
    """One line of the session's picture as drawn, by the key its layout states a route under (DT-28)."""

    key: str
    #: Its corners, from the end at its source to the end at its target.
    course: list[DiagramPicturePoint]
    #: Where its label is set; null for a line with none.
    label: DiagramPictureExtent | None
    #: Where the text at its source end, then at its target end, is set (a multiplicity, a role); null where none.
    ends: list[DiagramPictureExtent | None]
    #: Whether its source end, then its target end, draws a decoration.
    decorated: list[bool]
    #: The route the layout Save would store states for it, as a layout block writes one; null where none.
    route: DiagramLineRoute | None


class DiagramPartsPreviewResponse(Closed):
    """What the diagram would hold and draw after the commands — or the one that is refused.

    ``svg`` is null where the picture could not be drawn and ``warnings`` says why; ``diagram_entities`` is null
    exactly when ``refusal`` is set, because a refused session has no content to show.
    """

    diagram_entities: dict[str, Any] | None
    svg: str | None
    warnings: list[str]
    findings: list[DiagramPartFinding]
    refusal: DiagramPartRefusal | None
    #: The steps a deletion left without the flow they had (Q6), not connected again by a later command: the session
    #: may go on, and Save is refused until this is empty (AC-26).
    loose_ends: list[str]
    #: Each candidate the request named, judged on top of the session, in the order asked (AC-17).
    judged: list[DiagramPartCandidateJudgement]
    #: Whether the picture is drawn from a layout — the one Save would store — rather than PlantUML's own
    #: arrangement: on a type laid out on the canvas (data-type), once something was placed by hand.
    laid_out: bool
    #: Where the picture breaks a layout rule, on a type laid out on the canvas: what *Check layout* marks.
    layout_breaches: list[DiagramLayoutBreach]
    #: Each line as drawn, with the route its layout states, on a type laid out on the canvas: what a canvas shapes
    #: lines from (DT-28). Empty on any other type.
    drawn_lines: list[DiagramDrawnLine]
