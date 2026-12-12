"""ArchiMate diagrams stating no type box switch: state `type_boxes: automatic` (format 16, 0.14.0).

Up to 0.13.0 every ArchiMate view drew a computed box round two or more elements of one type, unless it stated
a ruled grouping. From 0.14.0 a new diagram draws no computed type box unless its author switches them on: the
`type_boxes` rendering option defaults to `own`. A diagram written before would lose its type boxes on its next
render. This step states the value it was drawn with, `automatic`, so its picture stays as it was.

A diagram stating a ruled grouping is left to `d21-archimate-box-switches`, which states `own` for it, as the
grouping implied; a diagram that states the switch either way keeps what it states. `apply()` adds the value to
the diagram's `rendering-options` — a block of its own after the diagram's type where it states none — and
leaves every other byte as it was.
"""

from __future__ import annotations

from src.application.artifacts.parsing import extract_yaml_block
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_blocks import with_block_stated
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.diagrams.authored_groupings import states_a_ruled_grouping
from src.domain.diagrams.diagram_type_field import DIAGRAM_TYPE_KEY, stated_diagram_type
from src.domain.diagrams.rendering_options import RENDERING_OPTIONS_KEY, stated_options
from src.domain.repository.frontmatter import (
    Frontmatter,
    opens_with_frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.yaml_documents import parse_yaml

_ARCHIMATE_PREFIX = "archimate-"
#: The switch, and the value every ArchiMate diagram without a ruled grouping was drawn with up to 0.13.0. Spelled
#: here, as a step spells the shape it writes: the step writes this value whatever the option comes to offer.
TYPE_BOXES, AUTOMATIC = "type_boxes", "automatic"


def _drawn_with_computed_type_boxes(frontmatter: object) -> bool:
    """Whether *frontmatter* is an ArchiMate diagram 0.13.0 drew with computed type boxes, stating no switch."""
    if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
        return False
    if not stated_diagram_type(frontmatter).startswith(_ARCHIMATE_PREFIX):
        return False
    if states_a_ruled_grouping(frontmatter.get("authored-groupings")):
        return False
    return TYPE_BOXES not in stated_options(frontmatter)


class ArchimateTypeBoxesStatedStep:
    id = "d22-archimate-type-boxes-stated"
    version = 1
    description = "State 'type_boxes: automatic' on ArchiMate diagrams drawn with computed type boxes"
    scanned_surface: ScannedSurface = "diagram_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel in list_frontmatter_candidate_files(view):
            content = view.read_text(rel)
            if content is None or not opens_with_frontmatter(content):
                continue
            if not _drawn_with_computed_type_boxes(extract_yaml_block(content)):
                continue
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"type-boxes:{rel}",
                    location=rel,
                    description=(
                        "a new diagram draws no computed type box unless its author switches them on; this "
                        "diagram was drawn with them, and says so now"
                    ),
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=f"state '{RENDERING_OPTIONS_KEY}': {TYPE_BOXES}: {AUTOMATIC}",
                )
            )
        return findings

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        outcomes: list[AppliedFinding] = []
        for finding in findings:
            content = view.read_text(finding.location)
            if content is None:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail="file no longer exists"))
                continue
            writer.write_text(finding.location, _rewritten(content))
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes


def _rewritten(content: str) -> str:
    reading = read_frontmatter(content)
    if not isinstance(reading, Frontmatter):
        return content
    frontmatter = parse_yaml(reading.text)
    if not _drawn_with_computed_type_boxes(frontmatter):
        return content
    options = {**stated_options(frontmatter), TYPE_BOXES: AUTOMATIC}
    return replace_frontmatter_text(
        content, with_block_stated(reading.text, RENDERING_OPTIONS_KEY, options, after=DIAGRAM_TYPE_KEY),
    )
