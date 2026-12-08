"""Add the source-evidence and lifecycle declarations to a repository's schemata (format 12, 0.14.0).

A kind's base schema or a relationship's metadata schema the repository holds that predates the fragment
gains each of its declarations it lacks (`ShippedDeclarationsStep`). Which files and which declarations is
`repo_default_source_evidence_schemata`'s to say; this step asks it.
"""

from __future__ import annotations

from src.application.repository_upgrade.steps._shipped_declarations import ShippedDeclarationsStep
from src.domain.repository.repo_default_source_evidence_schemata import (
    FRAGMENT_ATTRIBUTES,
    fragment_schema_files,
)


class SourceEvidenceDeclarationsStep(ShippedDeclarationsStep):
    id = "d19-source-evidence-declarations"
    description = "Declare the source-evidence block and Lifecycle State in schemata that predate them"
    attributes = frozenset(FRAGMENT_ATTRIBUTES)
    finding_prefix = "source-evidence-declarations"

    def files(self) -> frozenset[str]:
        return fragment_schema_files()
