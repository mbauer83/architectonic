"""ArchiMate diagrams stating a ruled grouping: state both box switches `own` (format 15, 0.14.0).

From 0.12.0 a ruled grouping (`authored-groupings` with a `rule:`) told the renderer that the diagram's boxes
were its own: once one was stated, no layer box and no type box was computed. 0.14.0 gives that decision two
switches of its own, the `layer_boxes` and `type_boxes` rendering options, and the renderer reads only them; a
ruled grouping is then one own box among computed ones. A diagram written before them would gain computed boxes
round whatever its groupings do not hold. This step states what the grouping implied, `own` for both, so the
picture is drawn byte for byte as it was.

`apply()` adds the two values to the diagram's `rendering-options` — a block of its own after the diagram's type
where it states none — and leaves every other byte as it was. A value the diagram already states is kept.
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
#: The two switches, and the value a ruled grouping implied for each before they existed.
_IMPLIED = {"layer_boxes": "own", "type_boxes": "own"}


def _unstated(frontmatter: object) -> dict[str, str]:
    """The switches an ArchiMate diagram stating a ruled grouping leaves unstated, with what the grouping implied."""
    if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
        return {}
    if not stated_diagram_type(frontmatter).startswith(_ARCHIMATE_PREFIX):
        return {}
    if not states_a_ruled_grouping(frontmatter.get("authored-groupings")):
        return {}
    stated = stated_options(frontmatter)
    return {name: value for name, value in _IMPLIED.items() if name not in stated}


class ArchimateBoxSwitchesStep:
    id = "d21-archimate-box-switches"
    version = 1
    description = "State both box switches 'own' on ArchiMate diagrams whose ruled groupings implied them"
    scanned_surface: ScannedSurface = "diagram_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel in list_frontmatter_candidate_files(view):
            content = view.read_text(rel)
            if content is None or not opens_with_frontmatter(content) or "rule:" not in content:
                continue
            if not (unstated := _unstated(extract_yaml_block(content))):
                continue
            stated = ", ".join(f"{name}: {value}" for name, value in unstated.items())
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"box-switches:{rel}",
                    location=rel,
                    description=(
                        "the diagram states a ruled grouping, which no longer turns its computed boxes off by "
                        "itself; its box switches say so now"
                    ),
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=f"state '{RENDERING_OPTIONS_KEY}': {stated}",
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
    if not (unstated := _unstated(frontmatter)):
        return content
    options = {**stated_options(frontmatter), **unstated}
    return replace_frontmatter_text(
        content, with_block_stated(reading.text, RENDERING_OPTIONS_KEY, options, after=DIAGRAM_TYPE_KEY),
    )
