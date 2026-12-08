"""Declare a role's `Assurance Clearance` in a role schema a repository already holds (format 14, 0.14.0).

The attribute is checked against the TLP 2.0 levels (`repo_default_attribute_schemata`). A repository that
holds a role schema from before it — every repository upgraded to format 12 does, since the source-evidence
block is declared on roles — gains the declaration after what the schema declares (`ShippedDeclarationsStep`).
"""

from __future__ import annotations

from src.application.repository_upgrade.steps._shipped_declarations import ShippedDeclarationsStep
from src.domain.repository.repo_default_attribute_schemata import ASSURANCE_CLEARANCE

_ROLE_SCHEMA = "attributes.role.schema.json"


class AssuranceClearanceDeclarationStep(ShippedDeclarationsStep):
    id = "d20-assurance-clearance-declaration"
    description = "Declare a role's Assurance Clearance, checked against the TLP 2.0 levels"
    attributes = frozenset({ASSURANCE_CLEARANCE})
    finding_prefix = "assurance-clearance-declaration"

    def files(self) -> frozenset[str]:
        return frozenset({_ROLE_SCHEMA})
