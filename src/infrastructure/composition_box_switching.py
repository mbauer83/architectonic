"""The box switches a composition turns, applied to its groupings over the picture it draws (`box_switching`).

The composition side of the one function: what "the picture drawn now" is for a composition — its body drawn
with given groupings and options, read through the one reader of PlantUML's pictures, and joined to the
diagram it states. PlantUML is asked only where a switch is turned off.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from src.application.modeling.diagram_identities import aliases_of
from src.application.modeling.diagram_layout_statement import joined_to_its_picture
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import Layout
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.rendering.layout.box_switching import BoxSwitching, Groupings, switched_boxes
from src.infrastructure.rendering.layout.diagram_picture import plantuml_drawing
from src.infrastructure.rendering.layout.plantuml_svg_reader import relation_text_for
from src.infrastructure.rendering.stated_aliases import aliases_stated_at


def composition_switching(
    diagram_type: str, before: Mapping[str, str], after: Mapping[str, str], groupings: Groupings, *,
    drawn: Callable[[Groupings, Mapping[str, str]], str],
    statements: Callable[[Groupings], Mapping[str, object]],
    repo_root: Path, proposed: Sequence[EntityRecord],
) -> BoxSwitching:
    """*groupings* with the switches from *before* to *after* applied; *drawn* is the composition's body for
    given groupings and options, *statements* what it states about its picture with given groupings."""
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415 - the process's catalogs
    from src.infrastructure.diagram_type_registry import get_diagram_type  # noqa: PLC0415 - the same registry

    stated_alias = aliases_of(proposed, aliases_stated_at(repo_root))

    def picture_of(stated: Groupings, options: Mapping[str, str]) -> tuple[RenderedPicture, LaidOutDiagram]:
        diagram = joined_to_its_picture(
            statements(stated), Layout(), process_runtime_catalogs().ontology, stated_alias, repo_root=repo_root,
        )
        drawing = plantuml_drawing(
            drawn(stated, options), repo_root, diagram_type, relation_text=relation_text_for(diagram),
        )
        return drawing.picture, diagram

    return switched_boxes(get_diagram_type(diagram_type).rendering_options, before, after, groupings, picture_of)
