"""Spaces seeded from group slugs: every group joins the space of its own slug.

Access is given on **spaces**. A space is the set of groups that name it — across the model, the diagrams
and the documents — so a slice of the repository is read and written as one. A repository that predates
spaces has groups and no spaces; where the same slug names a model project, a diagram collection and a
document collection, those were one slice all along, and this step says so: it declares one space per
group slug and puts each group in the space of its slug. An owner regroups afterwards; nothing moves on
disk either way.

The file is edited in place, line by line: a ``space:`` line is added under each group's ``slug:`` line
and the ``spaces:`` section is appended. Nothing is reparsed and re-dumped, so comments, ordering and
any key this step has no opinion about stay byte for byte.
"""

from __future__ import annotations

import re
import secrets
from typing import Any

import yaml  # type: ignore[import-untyped]

from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.domain.clock import epoch_seconds
from src.domain.repository.groups import UNCATEGORIZED
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.yaml_documents import parse_yaml

_PATH = ".arch-repo/groups.yaml"
_AXES = ("model-projects", "diagram-collections", "document-collections", "analysis-collections")
_SECTION = re.compile(r"^([A-Za-z][\w-]*):")
_SLUG_LINE = re.compile(r"^(?P<lead>\s*(?:-\s+)?)slug:\s*(?P<quote>[\"']?)(?P<slug>[^\"'#\s]+)(?P=quote)\s*(?:#.*)?$")


def _groups_without_a_space(loaded: object) -> list[tuple[str, str]]:
    """(axis section, slug) of every declared group that names no space; ``uncategorized`` is in none."""
    if not isinstance(loaded, dict):
        return []
    missing = []
    for axis in _AXES:
        entries = loaded.get(axis)
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or not entry.get("slug") or entry["slug"] == UNCATEGORIZED:
                continue
            if not entry.get("space"):
                missing.append((axis, str(entry["slug"])))
    return missing


def _declared_spaces(loaded: object) -> set[str]:
    spaces = loaded.get("spaces") if isinstance(loaded, dict) else None
    return {str(space["slug"]) for space in spaces or [] if isinstance(space, dict) and space.get("slug")}


def _loaded(content: str) -> Any:
    try:
        return parse_yaml(content)
    except yaml.YAMLError:
        # A groups.yaml that does not parse is the group-registry validation's to report.
        return None


def _with_spaces(content: str, missing: set[tuple[str, str]], undeclared: list[str]) -> str:
    """`content` with a ``space:`` line under each slug in `missing`, and `undeclared` spaces declared."""
    lines, section, out = content.splitlines(keepends=True), "", []
    has_spaces_section = False
    for line in lines:
        if (top := _SECTION.match(line)) is not None:
            section = top.group(1)
            has_spaces_section = has_spaces_section or section == "spaces"
        out.append(line)
        found = _SLUG_LINE.match(line.rstrip("\n"))
        if found is not None and (section, found.group("slug")) in missing:
            indent = " " * len(found.group("lead"))
            out.append(f"{indent}space: {found.group('slug')}\n")
    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    declarations = "".join(
        f"- slug: {slug}\n  id: SPC@{epoch_seconds()}.{secrets.token_urlsafe(6)}\n  name: {_title(slug)}\n"
        for slug in undeclared
    )
    if not declarations:
        return "".join(out)
    if not has_spaces_section:
        return "".join(out) + "spaces:\n" + declarations
    joined = "".join(out)
    return re.sub(r"(?m)^spaces:[ \t]*(?:\[\])?[ \t]*\n", lambda _: "spaces:\n" + declarations, joined, count=1)


def _title(slug: str) -> str:
    return " ".join(part.capitalize() for part in re.split(r"[-_]", slug) if part) or slug


class SpacesSeededFromGroupsStep:
    id = "spaces-seeded-from-group-slugs"
    version = 1
    description = f"Declare one space per group slug in {_PATH} and put each group in the space of its slug"
    scanned_surface: ScannedSurface = "group_registry"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        content = view.read_text(_PATH)
        missing = _groups_without_a_space(_loaded(content)) if content is not None else []
        if not missing:
            return []
        slugs = sorted({slug for _axis, slug in missing})
        return [
            UpgradeFinding(
                step_id=self.id,
                finding_id=f"groups-without-a-space:{_PATH}",
                location=_PATH,
                description=(
                    f"{len(missing)} group(s) are in no space ({', '.join(slugs)}); access is given on spaces"
                ),
                severity="error",
                auto_migratable=True,
                rewrite_summary="put each group in the space of its slug; declare the spaces that are missing",
            )
        ]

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
            loaded = _loaded(content)
            missing = _groups_without_a_space(loaded)
            declared = _declared_spaces(loaded)
            undeclared = sorted({slug for _axis, slug in missing} - declared)
            writer.write_text(finding.location, _with_spaces(content, set(missing), undeclared))
            outcomes.append(AppliedFinding(finding=finding, outcome="applied"))
        return outcomes
