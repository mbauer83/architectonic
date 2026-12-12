"""A technology node's aggregation of an artifact becomes its assignment (format 17, 0.14.0).

Every release up to 0.13.0 permitted `archimate-aggregation` from a technology node to an artifact. ArchiMate
states deployment as assignment, and 0.14.0's catalogue refuses the aggregation, so a repository holding one
no longer verifies. This step retypes each to `archimate-assignment`: the same two ends, its description,
multiplicities, specializations and metadata as they were, and every diagram that records it respelled to the
new id and drawn again (`RepoUpgradeWriter.retype_connection`, the product's write path for it).

Which relations it takes is the catalogue's to say, not a list of node types: an aggregation into an artifact
that the catalogue refuses while it permits the assignment between the same two types. That is the shape every
release allowed, for whichever types the catalogue treats as hosts.
"""

from __future__ import annotations

from src.application.repository_confinement import is_within
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.domain.artifact_id import parse_connection_id
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding

#: The relation retyped, the type it becomes and the type it reaches: spelled here, as a step spells the shape
#: it writes, whatever the catalogue comes to say of them.
AGGREGATION, ASSIGNMENT, ARTIFACT = "archimate-aggregation", "archimate-assignment", "artifact"


class NodeArtifactAssignmentStep:
    id = "d23-node-artifact-aggregation-assigned"
    version = 1
    description = "Retype a technology node's aggregation of an artifact to assignment"
    scanned_surface: ScannedSurface = "connection_declarations"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        registry = view.registry
        permitted = view.catalogs.module_catalog.aggregated_permitted_relationships()
        findings: list[UpgradeFinding] = []
        for relation in sorted(registry.connection_ids()):
            record = registry.get_connection(relation)
            if record is None or record.conn_type != AGGREGATION:
                continue
            source, target = registry.get_entity(record.source), registry.get_entity(record.target)
            if source is None or target is None or target.artifact_type != ARTIFACT:
                continue
            src, tgt = EntityTypeName(source.artifact_type), EntityTypeName(target.artifact_type)
            if permitted.permits(src, tgt, ConnectionTypeName(AGGREGATION)):
                continue
            if not permitted.permits(src, tgt, ConnectionTypeName(ASSIGNMENT)):
                continue
            findings.append(UpgradeFinding(
                step_id=self.id,
                finding_id=f"node-artifact-assignment:{relation}",
                location=str(record.path.relative_to(view.root)) if is_within(record.path, view.root)
                else str(record.path),
                description=(
                    f"{source.name} aggregates the artifact {target.name}: ArchiMate states deployment as "
                    "assignment, and the catalogue no longer permits the aggregation"
                ),
                severity="error",
                auto_migratable=True,
                rewrite_summary=f"retype {relation} to {ASSIGNMENT}, with every diagram that records it",
            ))
        return findings

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        outcomes: list[AppliedFinding] = []
        for finding in findings:
            relation = finding.finding_id.split(":", 1)[1]
            record = view.registry.get_connection(relation)
            if record is None or record.conn_type != AGGREGATION:
                outcomes.append(AppliedFinding(finding=finding, outcome="skipped", detail="already retyped"))
                continue
            key = parse_connection_id(relation)
            try:
                kept = writer.retype_connection(record.source, record.target, AGGREGATION, ASSIGNMENT)
            except ValueError as refused:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail=str(refused)))
                continue
            detail = (
                "kept as drawn by hand, so a body may still draw the aggregation: " + ", ".join(kept)
                if kept else f"{key.src_short} assigned to {key.tgt_short}"
            )
            outcomes.append(AppliedFinding(finding=finding, outcome="applied", detail=detail))
        return outcomes
