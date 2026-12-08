"""Join a C4 layout to the identities and endpoints of the C4 projection."""

from __future__ import annotations

from pathlib import Path

from src.diagram_types.c4._resolve import resolve_c4_state
from src.domain.artifact_id import canonical_entity_key
from src.domain.diagrams.diagram_selection import DiagramSelectionError
from src.domain.diagrams.layout.laid_out_diagram import ProjectedGeometry, ProjectionDrawingInput


def geometry_of_projection(
    config: dict[str, object], diagram_type: str, drawing: ProjectionDrawingInput, repo_root: Path,
    person_archimate_types: frozenset[str],
) -> ProjectedGeometry:
    """A C4 connection can be reversed or rolled up to another endpoint in the picture."""
    try:
        state = resolve_c4_state(
            config, diagram_type, repo_root, drawing.entities, drawing.connections, person_archimate_types,
        )
    except DiagramSelectionError:
        # A stored picture can outlive its scope. The caller still has the stored instance ids
        # and aliases it can infer from them, but the missing projection cannot identify its edges.
        return ProjectedGeometry()
    title_aliases = {item.alias for item in state.scope_items} if not state.draws_scope else set()
    return ProjectedGeometry(
        alias_by_instance={
            canonical_entity_key(item.local_id): item.alias
            for item in state.every_item() if item.alias not in title_aliases
        },
        relations={conn.key: (conn.src_alias, conn.tgt_alias) for conn in state.connections if conn.key},
    )
