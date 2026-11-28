"""The picture a canvas session shows of a diagram laid out on the canvas: what Save would store, drawn.

The layout is the one Save reconciles (`diagram_layout_reconciliation`) — the stored one, or none where the
session returned the diagram to automatic layout, with the session's moves applied and what appeared placed
— and the picture is PlantUML's, composed from it as every stored picture is (`laid_out_rendering`). A
diagram with no layout is PlantUML's picture byte for byte. A type not laid out on the canvas states no
layout at all, and its picture is PlantUML's.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.diagram_layout_statement import DeclaresElementKinds, joined_to_its_picture
from src.domain.diagrams.layout.layout_block import read_layout
from src.infrastructure.diagram_layout_reconciliation import LayoutChange, reconciled_source_and_layout
from src.infrastructure.rendering.laid_out_rendering import drawn_from_layout
from src.infrastructure.rendering.puml_runtime import render_puml_svg


@dataclass(frozen=True)
class SessionPicture:
    svg: str | None
    warnings: list[str]
    #: The layout block drawn from; None for a type not laid out on the canvas.
    layout: dict[str, object] | None


def drawn_with_layout(
    stored: Mapping[str, object], statements: Mapping[str, object], source: str, change: LayoutChange | None, *,
    repo_root: Path, ontology: DeclaresElementKinds, diagram_type: str,
) -> SessionPicture:
    """The picture of the diagram *statements* describe, generated as *source*, after the layout *change*; a
    *change* of None states that the type is not laid out on the canvas."""
    if change is None:
        svg, warnings = render_puml_svg(source, repo_root, diagram_type)
        return SessionPicture(svg, warnings, None)
    source, layout = reconciled_source_and_layout(
        stored, statements, source, change, repo_root=repo_root, ontology=ontology,
    )
    svg, warnings = render_puml_svg(source, repo_root, diagram_type)
    stated = read_layout(layout)
    if svg is None or stated.states_nothing():
        return SessionPicture(svg, warnings, layout)
    composed, why = drawn_from_layout(svg, joined_to_its_picture(statements, stated, ontology))
    return SessionPicture(composed, [*warnings, *why], layout)
