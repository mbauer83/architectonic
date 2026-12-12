"""GUI helper: PUML body generation and ephemeral preview rendering.

Used by the GUI REST server to build ArchiMate diagram PUML from a set of
entity + connection records chosen via the create-diagram form, and to render
transient PNG/SVG previews without persisting any files to the model.

Both the PUML generation and the PlantUML rendering reuse the same conventions
as the ``model_create_diagram`` / ``model_verify_file`` MCP tools (shared library
code from ``src.common``).
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from src.domain.diagrams.rendering_options import resolved_options
from src.domain.icons.resolved_icon import IconSource
from src.domain.modules.module_types import ElementClassName
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.renderer_capabilities import IconPresentingRenderer
from src.infrastructure.diagram_type_registry import get_diagram_type
from src.infrastructure.rendering.puml_runtime import (
    render_puml_preview as render_puml_preview,
)
from src.infrastructure.rendering.puml_runtime import render_puml_svg as render_puml_svg


@lru_cache(maxsize=1)
def _registry():
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    return get_module_registry()


@lru_cache(maxsize=None)
def junction_type_names() -> frozenset[str]:
    """The entity types the ontology classes as junctions. Shared with the selection rule, which
    needs the same answer to decide whether an unselected endpoint may be pulled into a diagram."""
    return frozenset(_registry().entity_types_with_class(ElementClassName("junction")))


def inject_archimate_includes(puml_body: str, repo_root: Path) -> str:
    from src.infrastructure.rendering.generic_puml_renderer import inject_archimate_includes as _inject

    return _inject(puml_body, repo_root)


def generate_puml_body(
    name: str,
    entity_records: list[EntityRecord],
    connection_records: list[ConnectionRecord],
    *,
    diagram_type: str = "archimate-business",
    repo_root: Path = Path("."),
    diagram_entities: dict[str, object] | None = None,
    diagram_connections: list[dict[str, object]] | None = None,
    edge_labels: dict[str, str] | None = None,
    label_attribute: str | None = None,
    authored_groupings: list[dict[str, object]] | None = None,
    icon_source: IconSource | None = None,
    rendering_options: Mapping[str, object] | None = None,
) -> str:
    """The body a diagram of *diagram_type* draws for these elements, by that type's renderer.

    *icon_source* is how an icon reference becomes a picture; a caller that holds the repository's
    index passes one, and a renderer that presents icons draws and embeds them. Without it, every
    element keeps its type glyph. *rendering_options* are the values the diagram states for the options
    its type offers; the rest are drawn at their defaults.
    """
    diagram_type_mod = get_diagram_type(diagram_type)
    extra: dict[str, object] = {}
    if icon_source is not None and isinstance(diagram_type_mod.renderer, IconPresentingRenderer):
        extra["icon_source"] = icon_source
    if edge_labels:
        extra["edge_labels"] = edge_labels
    if label_attribute:
        extra["label_attribute"] = label_attribute
    if authored_groupings:
        extra["authored_groupings"] = authored_groupings
    # The model the type draws from, as the write's own render prepares it (`diagram_render`): a data-type
    # attribute's typed reference becomes the words PlantUML draws.
    prepared = None if diagram_entities is None else diagram_type_mod.prepare_render_model(dict(diagram_entities), None)
    return diagram_type_mod.renderer.render_body(
        name,
        entity_records,
        connection_records,
        diagram_type,
        repo_root,
        diagram_entities=prepared,
        diagram_connections=diagram_connections,
        rendering_options=resolved_options(diagram_type_mod.rendering_options, rendering_options or {}),
        **extra,
    )
