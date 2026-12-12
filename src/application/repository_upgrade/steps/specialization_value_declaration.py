"""Declare an entity's `specialization` as one slug or a list of them in a held frontmatter schema (format 18,
0.14.0).

An entity may carry several specializations, written as a list (`specialization_values`). The shipped entity
frontmatter schema declared the key a string, and every repository holds a copy of it, so each entity carrying
two warned W041 about its own write. A held copy still declaring it as shipped then takes the shipped
declaration (`ShippedDeclarationsStep.superseded`); an operator's own declaration is kept as written.
"""

from __future__ import annotations

from src.application.repository_upgrade.steps._shipped_declarations import ShippedDeclarationsStep

_ENTITY_FRONTMATTER = "frontmatter.entity.schema.json"
_SPECIALIZATION = "specialization"


class SpecializationValueDeclarationStep(ShippedDeclarationsStep):
    id = "d24-specialization-value-declaration"
    description = "Declare an entity's specialization as one slug or a list of them"
    attributes = frozenset({_SPECIALIZATION})
    finding_prefix = "specialization-value-declaration"
    superseded = {_SPECIALIZATION: ({"type": "string"},)}

    def files(self) -> frozenset[str]:
        return frozenset({_ENTITY_FRONTMATTER})
