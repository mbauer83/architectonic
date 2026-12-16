"""The alias each element's record states, read from the repository a picture is drawn in.

A picture's join to its elements (`alias_by_instance`) asks each element's alias of its record, because
that is the alias the renderer declared it under. Here is where the records are: the repository at the
root the picture is drawn for, and the enterprise repository this process serves beside it, whose
elements an engagement's diagram may draw. For a picture drawn in a write's tree — its preview, its
stage — that is what was stated for the tree (`drawn_in_tree`): the repository the write is for, and
the store the write reads its records through.
"""

from __future__ import annotations

from pathlib import Path

from src.application.modeling.diagram_identities import StatedAlias, aliases_stated_in
from src.application.repo_path_helpers import drawn_in_tree, repo_root_for_diagram_path


def _served_enterprise_root() -> Path | None:
    from src.infrastructure.rest.routers import state  # noqa: PLC0415 — the process's served deployment

    return state.maybe_enterprise_root()


def aliases_stated_at(repo_root: Path) -> StatedAlias:
    """The alias each element's record states, for a picture drawn in the repository at *repo_root*.

    A stage's diagram is joined through the store its write reads: an index of the stage would scan the
    whole repository again, on every save, to learn the records that store already holds — and an element
    the write has only staged is in that store as well."""
    # Deferred: the index's write path renders pictures, which ask here.
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415

    drawn = drawn_in_tree(repo_root)
    repository = repo_root if drawn is None else drawn.repository
    records = drawn.records() if drawn is not None and drawn.records is not None else shared_artifact_index(
        [repository],
    )
    enterprise = _served_enterprise_root()
    beside = [] if enterprise is None or enterprise.resolve() == repository.resolve() else [enterprise]
    return aliases_stated_in(records, *[shared_artifact_index([root]) for root in beside])


def aliases_stated_for(diagram_path: Path) -> StatedAlias:
    """The alias each element's record states, for the diagram stored at *diagram_path*; none known for a
    path no repository holds."""
    root = repo_root_for_diagram_path(diagram_path)
    return aliases_stated_in() if root is None else aliases_stated_at(root)
