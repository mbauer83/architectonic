"""The body the generator draws for a diagram of model elements, with what the diagram says about them.

A diagram whose members are model elements states more than which ones: a second drawing of an
element (``occurrence``), a label or an icon for one drawing, a relation that ends at a further
drawing. Those live in ``diagram-entities`` and ``connections``, and the generator draws them only
when it is given them. Creating a diagram gave them; the two writes that regenerate a stored one —
a stated membership and a reconcile against the model — did not, so the regenerated body lost every
further drawing and every box that held only further drawings, while the frontmatter kept stating
them. Both regenerate through here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from src.application.diagram_occurrences import occurrence_statements
from src.application.modeling.diagram_render_input import render_entities_restored
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.artifact_id import canonical_entity_key
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.relation_key import labels_by_relation
from src.domain.diagrams.rendering_options import stated_options
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord

from .diagram_body_preparation import icons_for
from .parse_existing import ParsedDiagram


def instance_statements(
    parsed: ParsedDiagram, stated: dict[str, object] | None = None,
) -> dict[str, object] | None:
    """What the diagram states about its drawings, as the renderer reads it; None where it states nothing.

    *stated* is what the edit in hand passes as ``diagram_entities``, which replaces the stored
    statements. Which element a stored occurrence draws again is kept in the bindings block and put
    back here (`render_entities_restored`).
    """
    statements = stated if stated is not None else parsed.frontmatter.get("diagram-entities")
    if not isinstance(statements, dict):
        return None
    return render_entities_restored(dict(statements), parsed.bindings)


def further_drawings_of(
    instances: dict[str, object] | None, entities: Sequence[EntityRecord],
) -> frozenset[str]:
    """The occurrence ids *instances* states whose element is among *entities* — the further drawings
    the generator will draw, and so the ids a box may still name beside the entities' own."""
    drawn = {canonical_entity_key(entity.artifact_id) for entity in entities}
    return frozenset(
        occurrence_id for occurrence_id, backing_id in occurrence_statements(instances) if backing_id in drawn
    )


def generated_body(
    parsed: ParsedDiagram,
    entities: list[EntityRecord],
    connections: list[ConnectionRecord],
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    groupings: list[dict[str, object]],
    instances: dict[str, object] | None,
    rendering_options: Mapping[str, str] | None = None,
    edge_labels: Mapping[str, str] | None = None,
) -> str:
    """The stored diagram's body over *entities* and *connections*, drawn by its type's renderer with the
    rendering options and the arrow labels it states — or *rendering_options* and *edge_labels*, what the
    edit in hand stores in their place."""
    from src.infrastructure.rendering.diagram_builder import generate_puml_body  # noqa: PLC0415

    frontmatter = parsed.frontmatter
    drawn_connections = frontmatter.get("connections")
    return generate_puml_body(
        str(frontmatter.get("name", "")),
        entities,
        connections,
        diagram_type=diagram_type_of(frontmatter),
        repo_root=repo_root,
        diagram_entities=instances,
        diagram_connections=(
            [item for item in drawn_connections if isinstance(item, dict)]
            if isinstance(drawn_connections, list) else None
        ),
        edge_labels=(
            labels_by_relation(frontmatter.get("edge-labels")) if edge_labels is None else dict(edge_labels)
        ) or None,
        authored_groupings=groupings or None,
        icon_source=icons_for(verifier, instances),
        rendering_options=stated_options(frontmatter) if rendering_options is None else rendering_options,
    )
