"""The alias each element's record states, read from the repository a picture is drawn in.

A picture's join to its elements (`alias_by_instance`) asks each element's alias of its record, because
that is the alias the renderer declared it under. Here is where the records are: the repository at the
root the picture is drawn for, and the enterprise repository this process serves beside it, whose
elements an engagement's diagram may draw.
"""

from __future__ import annotations

from pathlib import Path

from src.application.modeling.diagram_identities import ElementRecords, StatedAlias, aliases_stated_in
from src.application.repo_path_helpers import repo_root_for_diagram_path


def _served_enterprise_root() -> Path | None:
    from src.infrastructure.rest.routers import state  # noqa: PLC0415 — the process's served deployment

    return state.maybe_enterprise_root()


def aliases_stated_at(repo_root: Path) -> StatedAlias:
    """The alias each element's record states, for a picture drawn in the repository at *repo_root*."""
    # Deferred: the index's write path renders pictures, which ask here.
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415

    enterprise = _served_enterprise_root()
    roots = [repo_root, *([enterprise] if enterprise is not None and enterprise.resolve() != repo_root.resolve()
                          else [])]
    stores: list[ElementRecords] = [shared_artifact_index([root]) for root in roots]
    return aliases_stated_in(*stores)


def aliases_stated_for(diagram_path: Path) -> StatedAlias:
    """The alias each element's record states, for the diagram stored at *diagram_path*; none known for a
    path no repository holds."""
    root = repo_root_for_diagram_path(diagram_path)
    return aliases_stated_in() if root is None else aliases_stated_at(root)
