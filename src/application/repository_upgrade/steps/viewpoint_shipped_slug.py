"""Settle a repository viewpoint whose slug the product has started to ship.

A repository's definitions are merged with the shipped catalogue by slug, and a slug two tiers both
define is refused: the catalogue would not load. A release that ships a new viewpoint therefore breaks
every repository that already defined one under that slug.

A local definition that says what the shipped one says (the same content digest) is the shipped one,
kept in a second place: it is removed, and everything naming the slug goes on naming the same
definition. A local definition that says something else is the repository's own: it keeps its content
under the first free slug `<slug>-local`, `<slug>-local-2`, …, and what named it — a diagram's or
matrix's `viewpoint:` application, the pins file, a fork's `forked_from` — is respelled to follow it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import yaml  # type: ignore[import-untyped]

from src.application.artifacts.parsing import extract_yaml_block
from src.application.repository_upgrade.ports import RepoUpgradeView, RepoUpgradeWriter
from src.application.repository_upgrade.steps._frontmatter_blocks import with_block
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.application.viewpoints.pins import PINS_PATH, pinned_slugs_in, pins_text
from src.domain.repository.frontmatter import (
    Frontmatter,
    opens_with_frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding
from src.domain.viewpoints.viewpoint_lineage import definition_digest
from src.domain.viewpoints.viewpoint_parsing import viewpoint_catalog_from_mapping
from src.domain.viewpoints.viewpoint_serialization import viewpoint_catalog_to_mapping
from src.domain.viewpoints.viewpoints import ViewpointCatalog, ViewpointDefinition
from src.domain.yaml_documents import parse_yaml

_PATH = ".arch-repo/viewpoints.yaml"
_APPLICATION_KEY = "viewpoint"
_LOCAL_SUFFIX = "-local"


def _local_catalog(view: RepoUpgradeView) -> ViewpointCatalog | None:
    content = view.read_text(_PATH)
    if content is None:
        return None
    try:
        loaded: object = parse_yaml(content) or {}
        return viewpoint_catalog_from_mapping(loaded) if isinstance(loaded, Mapping) else None
    except Exception:  # noqa: BLE001 — a malformed file is the declaration scan step's finding
        return None


def _free_slug(slug: str, taken: frozenset[str]) -> str:
    candidates = (f"{slug}{_LOCAL_SUFFIX}" + ("" if n == 1 else f"-{n}") for n in range(1, len(taken) + 2))
    return next(candidate for candidate in candidates if candidate not in taken)


def _renames(local: ViewpointCatalog, shipped: ViewpointCatalog) -> dict[str, str | None]:
    """Each colliding local slug, mapped to the slug its definition moves to, or to None when the local
    definition is the shipped one and is removed."""
    taken = {definition.slug for definition in (*local.entries, *shipped.entries)}
    renames: dict[str, str | None] = {}
    for definition in local.entries:
        shipped_definition = shipped.get(definition.slug)
        if shipped_definition is None:
            continue
        if definition_digest(definition) == definition_digest(shipped_definition):
            renames[definition.slug] = None
            continue
        renamed = _free_slug(definition.slug, frozenset(taken))
        taken.add(renamed)
        renames[definition.slug] = renamed
    return renames


def _settled(definition: ViewpointDefinition, renames: Mapping[str, str | None]) -> ViewpointDefinition:
    slug = renames.get(definition.slug) or definition.slug
    lineage = definition.forked_from
    if lineage is not None and renames.get(lineage.slug):
        lineage = replace(lineage, slug=str(renames[lineage.slug]))
    return replace(definition, slug=slug, forked_from=lineage)


def _applied_slug(content: str) -> str | None:
    if not opens_with_frontmatter(content):
        return None
    frontmatter = extract_yaml_block(content)
    if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
        return None
    application = frontmatter.get(_APPLICATION_KEY)
    return str(application.get("slug")) if isinstance(application, dict) else None


def _respelled_application(content: str, renamed: str) -> str:
    reading = read_frontmatter(content)
    if not isinstance(reading, Frontmatter):
        return content
    frontmatter = parse_yaml(reading.text)
    application = frontmatter.get(_APPLICATION_KEY) if isinstance(frontmatter, dict) else None
    if not isinstance(application, dict):
        return content
    respelled = with_block(reading.text, _APPLICATION_KEY, {**application, "slug": renamed})
    return replace_frontmatter_text(content, respelled)


def _description(slug: str, renamed: str | None) -> tuple[str, str]:
    if renamed is None:
        return (
            f"viewpoint '{slug}' is defined here and shipped by the product with the same content",
            f"remove the local copy of '{slug}'; everything naming it goes on naming the same definition",
        )
    return (
        f"viewpoint '{slug}' is defined here and shipped by the product with different content",
        f"keep the local definition as '{renamed}', and respell the applications, pins and forks naming it",
    )


class ViewpointShippedSlugStep:
    id = "viewpoint-shipped-slug"
    version = 1
    description = f"Settle a viewpoint in {_PATH} whose slug the product now ships"
    scanned_surface: ScannedSurface = "customizations"

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        local = _local_catalog(view)
        if local is None:
            return []
        findings: list[UpgradeFinding] = []
        for slug, renamed in _renames(local, view.catalogs.viewpoints).items():
            description, rewrite = _description(slug, renamed)
            findings.append(
                UpgradeFinding(
                    step_id=self.id,
                    finding_id=f"shipped-viewpoint-slug:{slug}",
                    location=_PATH,
                    description=description,
                    severity="warning",
                    auto_migratable=True,
                    rewrite_summary=rewrite,
                )
            )
        return findings

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        local = _local_catalog(view)
        if local is None:
            return [
                AppliedFinding(finding=finding, outcome="error", detail="file no longer parses") for finding in findings
            ]
        renames = _renames(local, view.catalogs.viewpoints)
        kept = tuple(_settled(d, renames) for d in local.entries if d.slug not in renames or renames[d.slug])
        mapping = viewpoint_catalog_to_mapping(ViewpointCatalog(kept))
        writer.write_text(_PATH, str(yaml.safe_dump(mapping, sort_keys=False)))
        moved = {slug: renamed for slug, renamed in renames.items() if renamed is not None}
        self._respell_applications(view, writer, moved)
        self._respell_pins(view, writer, moved)
        return [AppliedFinding(finding=finding, outcome="applied") for finding in findings]

    @staticmethod
    def _respell_applications(view: RepoUpgradeView, writer: RepoUpgradeWriter, moved: Mapping[str, str]) -> None:
        for rel in list_frontmatter_candidate_files(view) if moved else ():
            content = view.read_text(rel)
            if content is None or (applied := _applied_slug(content)) is None or applied not in moved:
                continue
            writer.write_text(rel, _respelled_application(content, moved[applied]))

    @staticmethod
    def _respell_pins(view: RepoUpgradeView, writer: RepoUpgradeWriter, moved: Mapping[str, str]) -> None:
        content = view.read_text(PINS_PATH)
        if content is None or not moved:
            return
        pinned = pinned_slugs_in(content)
        if any(slug in moved for slug in pinned):
            writer.write_text(PINS_PATH, pins_text(tuple(moved.get(slug, slug) for slug in pinned)))
