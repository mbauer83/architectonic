"""Select the definitions shown in a viewpoint catalogue read."""

from __future__ import annotations

from src.domain.artifact_id import canonical_entity_key
from src.domain.purpose_lines import Prose
from src.domain.viewpoints.viewpoints import ViewpointCatalog, ViewpointDefinition


def list_viewpoints(catalog: ViewpointCatalog, *, stakeholder: str | None) -> list[ViewpointDefinition]:
    definitions = sorted(catalog.entries, key=lambda definition: definition.slug)
    if stakeholder is None:
        return definitions

    prose = stakeholder.strip().casefold()
    reference = canonical_entity_key(stakeholder)
    return [
        definition for definition in definitions
        if any(
            entry.text.casefold() == prose if isinstance(entry, Prose) else entry.key == reference
            for entry in definition.stakeholders
        )
    ]
