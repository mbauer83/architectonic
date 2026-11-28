"""W047 — a group that is not in exactly one space.

Access is given on spaces, and a space is the groups that name it. A group that names no space is reached
by nobody but those with a role on the whole repository; one that names a space the registry does not
declare is in a space nobody can be given; and a group declared twice on its axis under two spaces is in
both, which the partition forbids. Each is a state an administrator would not have chosen and cannot see
from the access pages, so the repository says it about itself.

The rule speaks only where a repository uses spaces at all — it declares at least one, or a group names
one. A repository from before spaces is told by the upgrade, once, not by every verification.

``uncategorized`` is in no space by definition: it and anything filed directly under the repository are
the repository-level remainder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.domain.repository.groups import UNCATEGORIZED, GroupAxis

_AXES: tuple[GroupAxis, ...] = ("model-project", "diagram-collection", "document-collection", "analysis-collection")


class SpacePartitionContribution:
    """W047: every group is in exactly one declared space."""

    diagnostic_codes: tuple[str, ...] = ("W047",)

    def run(self, ctx: Any, result: Any) -> None:
        from src.application.group_registry import load_group_registry  # noqa: PLC0415
        from src.application.verification.artifact_verifier_types import Issue, Severity  # noqa: PLC0415

        registry = load_group_registry(Path(ctx.location))
        groups = [(axis, entry) for axis in _AXES for entry in registry.list_axis(axis) if entry.slug != UNCATEGORIZED]
        if not registry.spaces and not any(entry.space for _axis, entry in groups):
            return

        def report(message: str) -> None:
            result.issues.append(Issue(Severity.WARNING, "W047", message, ctx.location))

        named: dict[tuple[GroupAxis, str], set[str]] = {}
        for axis, entry in groups:
            named.setdefault((axis, entry.slug), set()).add(entry.space)
        for (axis, slug), spaces in sorted(named.items()):
            if len(spaces) > 1:
                listed = ", ".join(sorted(space or "(none)" for space in spaces))
                report(f"Group '{slug}' ({axis}) is declared in more than one space: {listed}")
                continue
            (space,) = spaces
            if not space:
                report(
                    f"Group '{slug}' ({axis}) is in no space; only a role on the whole repository reaches it"
                )
            elif registry.find_space(space) is None:
                report(f"Group '{slug}' ({axis}) names the space '{space}', which is not declared")
