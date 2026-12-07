"""Remove the Properties rows whose value is empty from entity files (format 10, 0.14.0).

An empty value cell states nothing wherever the model reads one, and since 0.13.0 the write path
writes none: not for an attribute given as empty, and not for one the type's schema declares and the
entity does not state. A file written by an earlier release can still carry such rows, so its first
edit, whatever it changed, also rewrote the table. This step removes them once.

What a row is and where the section ends are `src.domain.repository.properties_section`'s to say;
this step asks it and writes what it answers. Every other byte of the file is kept, a table left with
no row takes the placeholder row the writer spells, and applying the step twice changes nothing.
"""

from __future__ import annotations

from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.repository.artifact_location import artifact_kind_declared_at
from src.domain.repository.properties_section import read_properties, without_unstated_values
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding


def _entity_files(view: RepoUpgradeView) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for rel in list_frontmatter_candidate_files(view):
        kind = artifact_kind_declared_at(rel)
        if kind is None or not kind.states_properties_table:
            continue
        content = view.read_text(rel)
        if content is not None:
            found.append((rel, content))
    return found


def _unstated(content: str) -> list[str]:
    return sorted(name for name, cell in (read_properties(content) or {}).items() if not cell.strip())


class UnstatedPropertyRowsStep:
    id = "d18-unstated-property-rows"
    version = 1
    description = "Remove Properties rows whose value is empty, which state nothing"
    scanned_surface: ScannedSurface = "entity_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel, content in _entity_files(view):
            if without_unstated_values(content) is None:
                continue
            names = _unstated(content)
            plural = "" if len(names) == 1 else "s"
            findings.append(UpgradeFinding(
                step_id=self.id,
                finding_id=f"unstated-property-rows:{rel}",
                location=rel,
                description=(
                    f"{len(names)} Properties row{plural} with an empty value ({', '.join(names)}), which "
                    "the next edit would remove as an unrelated change"
                ),
                severity="info",
                auto_migratable=True,
                rewrite_summary=f"remove {len(names)} empty Properties row{plural}",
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
            content = view.read_text(finding.location)
            if content is None:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail="file no longer exists"))
                continue
            normalised = without_unstated_values(content)
            if normalised is not None:
                writer.write_text(finding.location, normalised)
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes
