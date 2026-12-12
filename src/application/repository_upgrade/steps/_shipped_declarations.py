"""Add declarations the product now ships to the schemata a repository already holds.

The attribute schemata are copied into each repository, so a declaration the product adds to a schema the
repository holds reaches it only through a step: `default-schemata-ensure` adds a schema the repository
does not hold at all, whole, and never touches one it holds. A step built on `ShippedDeclarationsStep` adds
each of *its* declarations a held schema lacks, after what the schema declares, and changes nothing it
declares already — an operator's own declaration of the same name is kept as written. Where an earlier release
shipped a declaration the product has since changed, a held copy still stating it as shipped then
(`superseded`) takes the shipped one in its place: that is the product's text, not an operator's. Applying it
twice changes nothing.
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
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


class ShippedDeclarationsStep:
    """The declarations of `attributes` that the shipped schemata named by `files()` make, added where held
    copies lack them. A subclass names the step, the files and the declarations."""

    id: str
    version = 1
    description: str
    scanned_surface: ScannedSurface = "profiles"
    #: The declarations this step adds, by property name.
    attributes: frozenset[str]
    #: The finding id's prefix, before the file name.
    finding_prefix: str
    #: Declarations of `attributes` as earlier releases shipped them, by property name: a held copy still
    #: stating one of them as shipped takes the shipped declaration in its place.
    superseded: Mapping[str, tuple[object, ...]] = {}

    def files(self) -> frozenset[str]:
        raise NotImplementedError

    def _shipped(self) -> tuple[ShippedFile, ...]:
        names = self.files()
        return tuple(one for one in shipped_schemata() if one.key in names)

    def _missing(self, held: Mapping[str, object], shipped: ShippedFile) -> dict[str, object]:
        """The declarations of this step *shipped* makes and *held* lacks or states as superseded, in the shipped
        order."""
        shipped_properties = shipped.payload.get("properties")
        held_properties = held.get("properties") or {}
        if not isinstance(shipped_properties, Mapping) or not isinstance(held_properties, Mapping):
            return {}
        return {
            name: declaration for name, declaration in shipped_properties.items()
            if name in self.attributes
            and (name not in held_properties or held_properties[name] in self.superseded.get(name, ()))
        }

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        findings: list[UpgradeFinding] = []
        for shipped in self._shipped():
            held = _held_schema(view, shipped)
            missing = self._missing(held, shipped) if held is not None else {}
            if not missing:
                continue
            names = ", ".join(missing)
            findings.append(UpgradeFinding(
                step_id=self.id,
                finding_id=f"{self.finding_prefix}:{shipped.key}",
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
        by_location = {shipped.location: shipped for shipped in self._shipped()}
        outcomes: list[AppliedFinding] = []
        for finding in findings:
            shipped = by_location.get(finding.location)
            held = _held_schema(view, shipped) if shipped is not None else None
            if shipped is None or held is None:
                outcomes.append(AppliedFinding(finding=finding, outcome="error", detail="schema no longer readable"))
                continue
            missing = self._missing(held, shipped)
            if missing:
                writer.write_text(
                    finding.location, shipped_text({**held, "properties": {**held.get("properties", {}), **missing}}),
                )
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes
