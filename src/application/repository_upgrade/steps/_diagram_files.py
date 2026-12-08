"""The diagrams a repository holds, read for a step: which files are diagrams, and what each states.

One reading for the steps that rewrite a diagram's frontmatter, so they agree on what a diagram file is.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache

from src.application.artifacts.parsing import extract_yaml_block, parse_entity
from src.application.modeling.diagram_identities import StatedAlias
from src.application.repository_upgrade.ports import RepoUpgradeView
from src.application.repository_upgrade.steps._frontmatter_scan import list_frontmatter_candidate_files
from src.domain.artifact_id import is_entity_id, stable_id
from src.domain.repository.artifact_location import artifact_kind, artifact_kind_declared_at, source_globs
from src.domain.repository.frontmatter import opens_with_frontmatter


@dataclass(frozen=True)
class DiagramFile:
    """One diagram file: where it is, its text, and its frontmatter as a mapping."""

    location: str
    content: str
    frontmatter: dict[str, object]


def diagram_frontmatter(content: str | None) -> dict[str, object] | None:
    """The frontmatter of *content* when it is a diagram's, else None."""
    if content is None or not opens_with_frontmatter(content):
        return None
    frontmatter = extract_yaml_block(content)
    if not isinstance(frontmatter, dict) or str(frontmatter.get("artifact-type", "")) != "diagram":
        return None
    return frontmatter


def diagram_files(view: RepoUpgradeView) -> Iterator[DiagramFile]:
    """Every diagram the repository behind *view* holds."""
    for location in list_frontmatter_candidate_files(view):
        content = view.read_text(location)
        frontmatter = diagram_frontmatter(content)
        if content is not None and frontmatter is not None:
            yield DiagramFile(location, content, frontmatter)


def aliases_stated_in_view(view: RepoUpgradeView) -> StatedAlias:
    """The alias each element's record states in the repository behind *view*, by stable id: what its
    diagrams' bodies declare it under. Read through the record reader, once, when first asked."""

    @cache
    def stated() -> dict[str, str]:
        entity = artifact_kind("entity")
        locations = {location for glob in source_globs(entity) for location in view.list_files(glob)}
        records = (
            parse_entity(view.root / location, view.root, domain_names=frozenset())
            for location in sorted(locations) if artifact_kind_declared_at(location) is entity
        )
        return {
            stable_id(record.artifact_id): record.display_alias
            for record in records if record is not None and is_entity_id(record.artifact_id)
        }

    return lambda element: stated().get(stable_id(element))
