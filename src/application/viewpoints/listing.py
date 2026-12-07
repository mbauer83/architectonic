"""Select the definitions shown in a viewpoint catalogue read."""

from __future__ import annotations

from src.domain.artifact_id import canonical_entity_key
from src.domain.purpose_lines import Prose
from src.domain.viewpoints.viewpoints import ROLES_IN_LISTING_ORDER, ViewpointCatalog, ViewpointDefinition


def _listing_position(definition: ViewpointDefinition) -> tuple[int, str]:
    return ROLES_IN_LISTING_ORDER.index(definition.role), definition.slug


def list_viewpoints(catalog: ViewpointCatalog, *, stakeholder: str | None) -> list[ViewpointDefinition]:
    """The catalogue as every surface lists it: questions first, then diagram scopes, each by slug."""
    definitions = sorted(catalog.entries, key=_listing_position)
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
