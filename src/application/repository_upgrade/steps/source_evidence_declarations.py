"""Add the source-evidence and lifecycle declarations to a repository's schemata (format 12, 0.14.0).

The attribute schemata are copied into each repository, so a declaration the product adds reaches an
existing repository only through a step. A kind's base schema or a relationship's metadata schema the
repository does not hold at all is `default-schemata-ensure`'s to add, whole. One it does hold predates
the fragment: this step adds each declaration of the fragment it lacks, after what it declares, and
changes nothing it declares already — an operator's own declaration of `Source Repository` or
`Lifecycle State` is kept as written.

Which files and which declarations is `repo_default_source_evidence_schemata`'s to say; this step asks
it, and writes each file as a shipped schema is written. Applying the step twice changes nothing.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.domain.repository.repo_default_source_evidence_schemata import (
    FRAGMENT_ATTRIBUTES,
    fragment_schema_files,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.repository.shipped_defaults import ShippedFile, shipped_schemata, shipped_text


def _held_schema(view: RepoUpgradeView, shipped: ShippedFile) -> dict | None:
    content = view.read_text(shipped.location)
    if content is None:
        return None
    try:
        held = json.loads(content)
    except json.JSONDecodeError:
        return None  # Malformed JSON is schema-file-scan's finding.
    return held if isinstance(held, dict) and isinstance(held.get("properties", {}), dict) else None


def _missing(held: Mapping[str, object], shipped: ShippedFile) -> dict[str, object]:
    """The fragment's declarations *shipped* makes and *held* lacks, in the shipped order."""
    shipped_properties = shipped.payload.get("properties")
    held_properties = held.get("properties") or {}
    if not isinstance(shipped_properties, Mapping) or not isinstance(held_properties, Mapping):
        return {}
    return {
        name: declaration for name, declaration in shipped_properties.items()
        if name in FRAGMENT_ATTRIBUTES and name not in held_properties
    }


def _fragment_files() -> tuple[ShippedFile, ...]:
    names = fragment_schema_files()
    return tuple(one for one in shipped_schemata() if one.key in names)


class SourceEvidenceDeclarationsStep:
    id = "d19-source-evidence-declarations"
    version = 1
    description = "Declare the source-evidence block and Lifecycle State in schemata that predate them"
    scanned_surface: ScannedSurface = "profiles"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for shipped in _fragment_files():
            held = _held_schema(view, shipped)
            missing = _missing(held, shipped) if held is not None else {}
            if not missing:
                continue
            names = ", ".join(missing)
            findings.append(UpgradeFinding(
                step_id=self.id,
                finding_id=f"source-evidence-declarations:{shipped.key}",
                location=shipped.location,
                description=f"{shipped.key} does not declare {names}",
                severity="info",
                auto_migratable=True,
                rewrite_summary=f"declare {names}",
            ))
        return findings

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        by_location = {shipped.location: shipped for shipped in _fragment_files()}
        outcomes: list[AppliedFinding] = []
        for finding in findings:
            shipped = by_location.get(finding.location)
            held = _held_schema(view, shipped) if shipped is not None else None
            if shipped is None or held is None:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail="schema no longer readable"))
                continue
            missing = _missing(held, shipped)
            if missing:
                writer.write_text(
                    finding.location, shipped_text({**held, "properties": {**held.get("properties", {}), **missing}}),
                )
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes
