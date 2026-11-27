"""Sequence messages: rename `deactivate_target` to `deactivate_source` (owner decision Q4, 0.13.0).

The flag was always drawn as PlantUML `--`, which closes the activation of the message's *sender*,
not its receiver; the stored name said the opposite of the picture. 0.13.0 names it for what it
does and reads only the new name, so a message stored with the old one would stop closing its
activation. This step renames the key in the frontmatter of sequence diagrams.

As `multiplicity_rename` does, `apply()` replaces only the exact mapping-key token inside the
frontmatter span and leaves every other byte of the file — any edit or field this step has no
opinion about — untouched. The token is a message field: no other record of a sequence diagram has
a key of that name.
"""

from __future__ import annotations

import re

from src.application.artifacts.parsing import extract_yaml_block
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.diagrams.diagram_type_field import stated_diagram_type
from src.domain.repository.frontmatter import (
    Frontmatter,
    opens_with_frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding

_LEGACY_KEY = "deactivate_target"
_CURRENT_KEY = "deactivate_source"
_SEQUENCE = "sequence"
_MESSAGES = "message"

_LEGACY_KEY_TOKEN_RE = re.compile(rf"(?<![\w-]){_LEGACY_KEY}(?=\s*:)")


def _legacy_message_count(frontmatter: dict) -> int:
    entities = frontmatter.get("diagram-entities")
    messages = entities.get(_MESSAGES) if isinstance(entities, dict) else None
    if not isinstance(messages, list):
        return 0
    return sum(1 for message in messages if isinstance(message, dict) and _LEGACY_KEY in message)


class SequenceDeactivateSourceRenameStep:
    id = "d16-sequence-deactivate-source"
    version = 1
    description = f"Rename sequence messages' {_LEGACY_KEY} to {_CURRENT_KEY}"
    scanned_surface: ScannedSurface = "diagram_frontmatter"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for rel in list_frontmatter_candidate_files(view):
            content = view.read_text(rel)
            if content is None or not opens_with_frontmatter(content):
                continue
            frontmatter = extract_yaml_block(content)
            if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
                continue
            if stated_diagram_type(frontmatter) != _SEQUENCE:
                continue
            count = _legacy_message_count(frontmatter)
            if not count:
                continue
            plural = "" if count == 1 else "s"
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"legacy-{_LEGACY_KEY}:{rel}",
                    location=rel,
                    description=(
                        f"{count} sequence message{plural} use the former '{_LEGACY_KEY}' key, which this "
                        "version no longer reads"
                    ),
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=f"rename '{_LEGACY_KEY}' -> '{_CURRENT_KEY}' on {count} message{plural}",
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
            writer.write_text(finding.location, self._rewrite(content))
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes

    def _rewrite(self, content: str) -> str:
        reading = read_frontmatter(content)
        if not isinstance(reading, Frontmatter):
            return content
        return replace_frontmatter_text(content, _LEGACY_KEY_TOKEN_RE.sub(_CURRENT_KEY, reading.text))
