"""A diagram write and the structure its type declares: what a new one starts with, and what is refused.

A new diagram starts with the nodes its type asks a minimum of (`starting_content`). A write of a
diagram's own content is refused for a refusing finding the stored content did not already have
(the delta rule, owner decision Q3), under the rule's code and naming the nodes it is about. A
finding the stored diagram already carried is the verifier's warning, never a reason to block an
unrelated edit. One refusal for create (where nothing was stored) and edit.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.structure.content import DiagramContent, diagram_content, stored_entities
from src.domain.diagrams.structure.evaluation import introduced_refusals
from src.domain.diagrams.structure.starting_content import starting_content

from .types import WriteResult

_ENTITIES = "diagram-entities"
_CONNECTIONS = "connections"
_BINDINGS = "bindings"


def with_starting_content(
    verifier: ArtifactVerifier, diagram_type: str, entities: dict[str, object] | None, connections: object,
) -> dict[str, object] | None:
    """*entities* with what a new diagram of *diagram_type* starts with, where the type draws from them."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    if module is None or module.structure.is_empty() or not module.body_is_rendered_from_diagram_entities:
        return entities
    content = diagram_content(entities or {}, connections)
    started = starting_content(content, module.structure, lambda kind, number: f"{kind}-{number}")
    return entities if started is content else stored_entities(started)


def refused_for_structure(
    *,
    verifier: ArtifactVerifier,
    diagram_type: str,
    stored_frontmatter: Mapping[str, object] | None,
    entities: object,
    connections: object,
    bindings: object,
    path: Path,
    artifact_id: str,
    warnings: list[str],
) -> WriteResult | None:
    """The refusal for what this write introduces against its type's declared structure, or None.

    *stored_frontmatter* is the diagram as stored; None for one being created, where nothing was.
    """
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    if module is None or module.structure.is_empty():
        return None
    before = (
        diagram_content(
            stored_frontmatter.get(_ENTITIES), stored_frontmatter.get(_CONNECTIONS), stored_frontmatter.get(_BINDINGS),
        )
        if stored_frontmatter is not None else DiagramContent()
    )
    refusals = introduced_refusals(
        before, diagram_content(entities, connections, bindings), module.structure, module.structure_checks(),
    )
    if not refusals:
        return None
    return WriteResult(
        wrote=False, path=path, artifact_id=artifact_id, content=None, warnings=warnings,
        verification={
            "path": str(path), "file_type": "diagram", "valid": False,
            "issues": [
                {"severity": "error", "code": finding.code, "message": finding.message, "location": str(path),
                 "details": {"subjects": list(finding.subjects)}}
                for finding in refusals
            ],
        },
    )
