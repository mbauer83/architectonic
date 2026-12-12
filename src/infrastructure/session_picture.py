"""The picture a canvas session shows of a diagram laid out on the canvas: what Save would store, drawn.

The layout is the one Save reconciles (`diagram_layout_reconciliation`) — the stored one, or none where the
session returned the diagram to automatic layout, with the session's moves applied and what appeared placed
— and the picture is PlantUML's, composed from it as every stored picture is (`laid_out_rendering`). A
diagram with no layout is PlantUML's picture with only its relation notation finished. A type not laid out
on the canvas states no layout at all, and its picture is PlantUML's, finished the same way.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.modeling.diagram_layout_statement import joined_to_its_picture, own_shapes_of
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import read_layout
from src.domain.diagrams.layout.picture_checks import check_picture
from src.domain.diagrams.layout.picture_findings import KEPT_BY_THE_ROUTER
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.diagram_layout_reconciliation import LayoutChange, reconciled_source_and_layout
from src.infrastructure.rendering.laid_out_rendering import Finishing, composed_from, finished_picture, finishing_of
from src.infrastructure.rendering.layout.carried_shapes import owners_of
from src.infrastructure.rendering.layout.drawn_lines import drawn_lines
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture, relation_text_for
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from src.infrastructure.rendering.stated_aliases import aliases_stated_at

if TYPE_CHECKING:
    from src.application.runtime_catalogs import RuntimeCatalogs


@dataclass(frozen=True)
class LayoutBreach:
    """One place the picture breaks a layout rule (*Check layout*): what, the records whose shapes it concerns, and
    where each shape it concerns that no record draws is (a note against a card) — that note's card among the
    records."""

    defect: str
    nodes: list[str]
    areas: list[Extent] = field(default_factory=list)


def _breaches(
    svg: str | None, record_by_alias: Mapping[str, str], *, laid_out: bool, drawn: RenderedPicture | None = None,
) -> list[LayoutBreach]:
    """Where *svg* breaks the rules its geometry decides — the router's own only once a layout drew it, as the
    verifier reports them (`picture_issues`) — each by the records it concerns. A shape no record draws counts for
    the record it belongs to in PlantUML's picture *drawn* (`owners_of`), and is named by where it is. None for an
    unreadable picture."""
    picture = read_rendered_picture(svg) if svg is not None else None
    if not isinstance(picture, RenderedPicture):
        return []
    owners = owners_of(drawn, record_by_alias) if drawn is not None else {}

    def breach(defect: str, shapes: tuple[str, ...]) -> LayoutBreach:
        records = [record_by_alias[alias] for alias in (*shapes, *(owners[one] for one in shapes if one in owners))
                   if alias in record_by_alias]
        areas = [picture.elements[alias].extent for alias in shapes
                 if alias not in record_by_alias and alias in picture.elements]
        return LayoutBreach(defect, list(dict.fromkeys(records)), areas)

    return [
        breach(str(finding.defect), finding.shapes)
        for finding in check_picture(picture).findings
        if laid_out or finding.defect not in KEPT_BY_THE_ROUTER
    ]


@dataclass(frozen=True)
class SessionPicture:
    svg: str | None
    warnings: list[str]
    #: The layout block Save would store; None for a type not laid out on the canvas.
    layout: dict[str, object] | None
    #: Whether the picture is drawn from that layout: False where none states anything, and where it cannot be
    #: applied (a line it leaves no route), the picture then PlantUML's and the warnings saying why.
    laid_out: bool = False
    #: Where the picture breaks a layout rule (*Check layout*).
    breaches: list[LayoutBreach] = field(default_factory=list)
    #: Each line the diagram states a relation for, as drawn (`drawn_lines`), with the route the layout states for
    #: it (`route`, as the layout block writes one; None where it states none): what a canvas shapes lines from.
    lines: list[dict[str, object]] = field(default_factory=list)


def _lines(svg: str | None, diagram: LaidOutDiagram, layout: Mapping[str, object]) -> list[dict[str, object]]:
    picture = read_rendered_picture(svg, relation_text=relation_text_for(diagram)) if svg is not None else None
    if not isinstance(picture, RenderedPicture):
        return []
    stated = layout.get("relations")
    routes = stated if isinstance(stated, Mapping) else {}
    return [{**asdict(line), "route": routes.get(line.key)} for line in drawn_lines(picture, diagram)]


def drawn_with_layout(
    stored: Mapping[str, object], statements: Mapping[str, object], source: str, change: LayoutChange | None, *,
    repo_root: Path, catalogs: RuntimeCatalogs, diagram_type: str,
) -> SessionPicture:
    """The picture of the diagram *statements* describe, generated as *source*, after the layout *change*; a
    *change* of None states that the type is not laid out on the canvas. Finished as a stored picture is
    (`laid_out_rendering`): in its type's own notation, its relation notation corrected, and composed from the
    layout where there is one."""
    stated_alias = aliases_stated_at(repo_root)
    finishing = finishing_of(statements, catalogs, stated_alias, repo_root=repo_root)
    # The picture before its layout: in the type's own notation and its relations' declared notation.
    unlaid = Finishing(notated=finishing.notated, own=finishing.own)
    if change is None:
        svg, warnings = render_puml_svg(source, repo_root, diagram_type, finishing=unlaid)
        return SessionPicture(svg, warnings, None)
    ontology = catalogs.ontology
    # A picture of a session stores nothing, so what its layout leaves out is the save's to say.
    source, layout = reconciled_source_and_layout(
        stored, statements, source, change, repo_root=repo_root, ontology=ontology, warnings=[],
    )
    stated = read_layout(layout)
    svg, warnings = render_puml_svg(
        source, repo_root, diagram_type,
        for_a_layout=not stated.states_nothing(),
    )
    records = {alias: record for record, alias in own_shapes_of(statements, ontology).items()}
    joined = joined_to_its_picture(statements, stated, ontology, stated_alias, repo_root=repo_root)
    if svg is None:
        return SessionPicture(svg, warnings, layout, breaches=_breaches(svg, records, laid_out=False),
                              lines=_lines(svg, joined, layout))
    corrected, uncorrected = finished_picture(svg, unlaid)
    if stated.states_nothing():
        return SessionPicture(corrected, [*warnings, *uncorrected], layout,
                              breaches=_breaches(corrected, records, laid_out=False),
                              lines=_lines(corrected, joined, layout))
    # Corrected first and composed second, as `finished_picture` does it, so that a warning here is the layout's.
    composed, why, applied = composed_from(corrected, joined)
    drawn = read_rendered_picture(corrected, relation_text=relation_text_for(joined))
    return SessionPicture(composed, [*warnings, *uncorrected, *why], layout, laid_out=applied, breaches=_breaches(
        composed, records, laid_out=applied, drawn=drawn if isinstance(drawn, RenderedPicture) else None),
        lines=_lines(composed, joined, layout))
