"""Group value types for the three independent artifact-grouping axes.

Groups are directory-based: membership is derived from the file path, never stored
in frontmatter. This module contains pure value types — no infrastructure imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

GroupAxis = Literal["model-project", "diagram-collection", "document-collection", "analysis-collection"]

#: The kinds of artifact a space can hold: those filed in groups a space is made of.
SPACE_KINDS = ("entity", "connection", "diagram", "document")

UNCATEGORIZED = "uncategorized"
"""Uniform fallback group returned by group_fn when no group segment is present."""


@dataclass(frozen=True)
class GroupEntry:
    """A single group within one axis.

    slug   — directory name; the human-readable locator passed to tools.
    id     — stable opaque identifier (``GRP@epoch.random``); survives rename/tier-crossing.
    name   — display name; cheaply mutable without a file move.
    default — model-project axis only: the initially-selected group in the GUI.
    """

    slug: str
    id: str
    name: str
    description: str = ""
    order: int = 0
    archived: bool = False
    default: bool = False
    meta_ontology: str = ""           # model-project only: ontology framework restriction
    type_filter: tuple[str, ...] = ()  # diagram/document-collection only: allowed artifact types
    space: str = ""                    # slug of the one space the group is in; empty: in none


@dataclass(frozen=True)
class SpaceEntry:
    """A space: the unit access is given on, made of groups from every axis.

    A space owns no directory. It is the set of groups that name it, so the same slice of the model, its
    diagrams and its documents is read and written together, and no file moves when a space is drawn.

    slug — what a group's ``space`` names, and what a role assignment's scope carries.
    id   — stable opaque identifier (``SPC@epoch.random``); survives a rename.
    """

    slug: str
    id: str
    name: str
    description: str = ""


@dataclass(frozen=True)
class GroupRegistry:
    """In-memory representation of .arch-repo/groups.yaml.

    Synthesised ``uncategorized`` entries are always present (guaranteed by loader).
    """

    model_projects: tuple[GroupEntry, ...] = field(default_factory=tuple)
    diagram_collections: tuple[GroupEntry, ...] = field(default_factory=tuple)
    document_collections: tuple[GroupEntry, ...] = field(default_factory=tuple)
    analysis_collections: tuple[GroupEntry, ...] = field(default_factory=tuple)
    spaces: tuple[SpaceEntry, ...] = field(default_factory=tuple)

    def space_content(self) -> dict[str, dict[str, frozenset[str]]]:
        """The groups each space holds, by the kind of artifact filed in them: space → kind → slugs.

        Every declared space is named, holding nothing where no group names it. Entities and their
        connections are filed in the same groups; icons and scratchpads are filed in none a space can hold.
        """
        held: dict[str, dict[str, set[str]]] = {space.slug: {} for space in self.spaces}
        for kinds, entries in (
            (("entity", "connection"), self.model_projects),
            (("diagram",), self.diagram_collections),
            (("document",), self.document_collections),
        ):
            for entry in entries:
                if entry.space in held:
                    for kind in kinds:
                        held[entry.space].setdefault(kind, set()).add(entry.slug)
        return {
            space: {kind: frozenset(slugs) for kind, slugs in by_kind.items()} for space, by_kind in held.items()
        }

    def find_space(self, slug: str) -> SpaceEntry | None:
        return next((space for space in self.spaces if space.slug == slug), None)

    def space_of(self, axis: GroupAxis, slug: str) -> str | None:
        """The space the group is in, by its slug; None for a group in none — ``uncategorized`` always,
        and content filed directly under the repository, which only a repository-level grant reaches."""
        entry = self.find(axis, slug)
        return entry.space or None if entry is not None else None

    def _by_axis(self, axis: GroupAxis) -> tuple[GroupEntry, ...]:
        if axis == "model-project":
            return self.model_projects
        if axis == "diagram-collection":
            return self.diagram_collections
        if axis == "analysis-collection":
            return self.analysis_collections
        return self.document_collections

    def find(self, axis: GroupAxis, slug: str) -> GroupEntry | None:
        for entry in self._by_axis(axis):
            if entry.slug == slug:
                return entry
        return None

    def list_axis(self, axis: GroupAxis, *, include_archived: bool = True) -> list[GroupEntry]:
        entries = list(self._by_axis(axis))
        if not include_archived:
            entries = [e for e in entries if not e.archived]
        return sorted(entries, key=lambda e: (e.order, e.slug))

    def default_model_project(self) -> GroupEntry | None:
        for entry in self.model_projects:
            if entry.default:
                return entry
        return None

    def is_valid_target(self, axis: GroupAxis, slug: str) -> bool:
        """Return True if slug is registered (existing folder check is infra-layer concern)."""
        return self.find(axis, slug) is not None
