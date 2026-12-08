"""PlantUML's own picture of a diagram, read, and the first layout written down from it.

What an editor arranges and what a layout is first taken over from is the picture PlantUML draws of
the diagram's body — never a laid-out picture, which is already the layout's. Read here once for the
REST surface and the MCP tools alike, through the one reader of PlantUML's structure.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from src.application.modeling.diagram_layout_statement import DeclaresElementKinds, joined_to_its_picture
from src.application.puml_relation_parsing import without_layout_links
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.layout_block import Layout
from src.domain.diagrams.layout.rendered_picture import NotReadable
from src.infrastructure.rendering.drawn_crash import LAYOUT_FAILURE
from src.infrastructure.rendering.layout.first_layout import first_layout
from src.infrastructure.rendering.layout.membership_placement import with_new_members
from src.infrastructure.rendering.layout.plantuml_svg_reader import (
    RelationText,
    RenderedDrawing,
    read_rendered_drawing,
    relation_text_for,
)
from src.infrastructure.rendering.stated_aliases import aliases_stated_at


class NotDrawn(ValueError):
    """PlantUML drew no picture of a diagram, or drew one the reader cannot read, with why."""


class RendererUnavailable(RuntimeError):
    """This installation cannot run PlantUML at all: a condition of the server, not of the diagram asked about.

    Not a `NotDrawn`, and not a `ValueError`, so no caller reports it as the request's fault.
    """


def plantuml_svg(
    puml_body: str, repo_root: Path, diagram_type: str, restyle_prepared: Callable[[str], str] | None = None,
    *, for_a_layout: bool = False,
) -> str:
    """PlantUML's own SVG of *puml_body*, its prepared body restyled where *restyle_prepared* says, and drawn
    as a picture a layout is drawn from is where *for_a_layout* (`render_puml_bytes`). Raises `NotDrawn`
    with PlantUML's warnings when there is none, `RendererUnavailable` when PlantUML is absent."""
    from src.application.verification.artifact_verifier_syntax import find_plantuml_jar  # noqa: PLC0415
    from src.infrastructure.rendering.puml_runtime import render_puml_svg  # noqa: PLC0415 - starts the renderer

    if find_plantuml_jar() is None:
        raise RendererUnavailable(
            "PlantUML is not installed for this server (plantuml.jar not found), so no diagram can be drawn "
            "or arranged here. Install it (`get-plantuml`) and retry."
        )
    svg, warnings = render_puml_svg(
        puml_body, repo_root, diagram_type, restyle_prepared=restyle_prepared, for_a_layout=for_a_layout,
    )
    if svg is None:
        raise NotDrawn(f"PlantUML could not draw the diagram: {'; '.join(warnings)}")
    return svg


def measure_composition(
    body: str, repo_root: Path, diagram_type: str, restyle_prepared: Callable[[str], str] | None = None,
) -> tuple[str, str]:
    """Return the generated source and the SVG it actually drew, including any necessary rank relaxation.

    Drawn for a layout, so without ortho where GraphViz cannot route it orthogonally. Where GraphViz
    cannot lay it out even so, the one retry is without the hidden positioning constraints. Save draws
    the recovered source.
    """
    try:
        return body, plantuml_svg(body, repo_root, diagram_type, restyle_prepared, for_a_layout=True)
    except NotDrawn as refusal:
        if LAYOUT_FAILURE not in str(refusal):
            raise
    body = without_layout_links(body)
    return body, plantuml_svg(body, repo_root, diagram_type, restyle_prepared, for_a_layout=True)


def plantuml_drawing(
    puml_body: str, repo_root: Path, diagram_type: str, *, relation_text: RelationText = RelationText.LABEL_AND_ENDS,
) -> RenderedDrawing:
    """PlantUML's picture of *puml_body*, read to be taken over by a layout, so drawn for one
    (`render_puml_bytes`). Raises `NotDrawn` where it is not drawn or not readable."""
    drawing = read_rendered_drawing(
        plantuml_svg(puml_body, repo_root, diagram_type, for_a_layout=True), relation_text=relation_text,
    )
    if isinstance(drawing, NotReadable):
        raise NotDrawn(f"The diagram's picture cannot be read: {drawing.met}")
    return drawing


def first_layout_of(
    puml_body: str, frontmatter: Mapping[str, object], repo_root: Path, ontology: DeclaresElementKinds
) -> Layout:
    """The layout a diagram starts from when it is first arranged: PlantUML's picture, as drawn."""
    diagram_type = diagram_type_of(frontmatter)
    diagram = joined_to_its_picture(frontmatter, Layout(), ontology, aliases_stated_at(repo_root), repo_root=repo_root)
    drawing = plantuml_drawing(puml_body, repo_root, diagram_type, relation_text=relation_text_for(diagram))
    return first_layout(drawing.picture, diagram)


def placed_on_its_picture(
    source: str, frontmatter: Mapping[str, object], layout: Layout, *, new: frozenset[str],
    repo_root: Path, ontology: DeclaresElementKinds,
) -> tuple[str, Layout]:
    """*layout* matched to the picture PlantUML draws of *source*, which *frontmatter* states: the instances
    in *new* placed beside their neighbours and every box it does not state fitted round its members.

    Answers the source as drawn too, which is the one to store: drawing may have relaxed its ranking.
    """
    source, svg = measure_composition(source, repo_root, diagram_type_of(frontmatter))
    diagram = joined_to_its_picture(frontmatter, layout, ontology, aliases_stated_at(repo_root), repo_root=repo_root)
    drawing = read_rendered_drawing(svg, relation_text=relation_text_for(diagram))
    if isinstance(drawing, NotReadable):
        raise NotDrawn(f"The diagram's picture cannot be read: {drawing.met}")
    return source, with_new_members(drawing.picture, diagram, new)
