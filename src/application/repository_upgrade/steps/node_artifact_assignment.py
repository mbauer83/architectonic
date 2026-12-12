"""A technology node's aggregation of an artifact becomes its assignment (format 17, 0.14.0).

Every release up to 0.13.0 permitted `archimate-aggregation` from a technology node to an artifact. ArchiMate
states deployment as assignment, and 0.14.0's catalogue refuses the aggregation, so a repository holding one
no longer verifies. This step retypes each to `archimate-assignment`: the same two ends, its description,
multiplicities, specializations and metadata as they were, and every diagram that records it respelled to the
new id and drawn again (`RepoUpgradeWriter.retype_connection`, the product's write path for it).

It does not redraw a diagram the product does not draw (owner, 2026-12-12). An assignment nests the artifact in
its node, so the picture of each diagram that shows a retyped pair changes once it is drawn again; the report
names every such diagram, in the plan and in the outcome, and says how to draw one again (`REDRAW`).

Which relations it takes is the catalogue's to say, not a list of node types: an aggregation into an artifact
that the catalogue refuses while it permits the assignment between the same two types. That is the shape every
release allowed, for whichever types the catalogue treats as hosts.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from src.application.repository_confinement import is_within
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.domain.artifact_id import parse_connection_id
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding

#: The relation retyped, the type it becomes and the type it reaches: spelled here, as a step spells the shape
#: it writes, whatever the catalogue comes to say of them.
AGGREGATION, ASSIGNMENT, ARTIFACT = "archimate-aggregation", "archimate-assignment", "artifact"

#: How a diagram kept as drawn is drawn again, on each surface: the diagram's own edit, giving its body up.
REDRAW = (
    "to draw one again, edit it with manual_layout false — `artifact_edit_diagram` over MCP, "
    "PUT /api/diagrams/{id} over REST, Draw automatically… on its page in the GUI — which replaces its "
    "hand-written body"
)


def _showing(view: RepoUpgradeView, relation: str) -> dict[str, str]:
    """The diagrams that record *relation*, by id, with their names."""
    return {one.artifact_id: one.name for one in view.registry.diagrams_referencing_artifact(relation)}


def _named(names: Mapping[str, str], diagram_ids: Iterable[str]) -> str:
    """Each diagram by its name and id, as a reader finds it and a tool takes it."""
    return ", ".join(f"{names[one]} ({one})" if one in names else one for one in diagram_ids)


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
            shown_in = _showing(view, relation)
            findings.append(UpgradeFinding(
                step_id=self.id,
                finding_id=f"node-artifact-assignment:{relation}",
                location=str(record.path.relative_to(view.root)) if is_within(record.path, view.root)
                else str(record.path),
                description=(
                    f"{source.name} aggregates the artifact {target.name}: ArchiMate states deployment as "
                    "assignment, and the catalogue no longer permits the aggregation"
                    + (f". Shown in {_named(shown_in, shown_in)}: an assignment nests the artifact in its node, so "
                       "each picture changes once drawn again" if shown_in else "")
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
            names = _showing(view, relation)
            try:
                drawn = writer.retype_connection(record.source, record.target, AGGREGATION, ASSIGNMENT)
            except ValueError as refused:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail=str(refused)))
                continue
            detail = f"{key.src_short} assigned to {key.tgt_short}"
            again = [one for one in drawn.recording if one not in drawn.kept_as_drawn]
            if again:
                detail += f"; drawn again, nested: {_named(names, again)}"
            if drawn.kept_as_drawn:
                detail += (f"; kept as drawn, so each still shows the aggregation until drawn again: "
                           f"{_named(names, drawn.kept_as_drawn)}; {REDRAW}")
            outcomes.append(AppliedFinding(finding=finding, outcome="applied", detail=detail))
        return outcomes
