"""Composition-root wiring for derivation strategies whose ``derive_fn`` needs more than
the bare ``ModelQuery``/``SourceModelSnapshot`` a strategy normally sees:

- ``viewpoint_execution`` needs a ``ViewpointCatalog`` and a ``RegistrySnapshot``, both
  built from real repo-root paths. The roots are those of the model the refresh is querying
  (`_repo_roots`), never roots stated in the parameters: parameters are stored with the diagram
  and a stored root is one machine's path. It reads the whole of those roots, whoever refreshes:
  what a derivation selects is stored in the diagram for all its readers, so it cannot be one
  reader's view; whom the answer is given to is `application.derivation.refresher_reach`'s.
- ``derived_relationships`` needs the ontology ``ModuleCatalog`` the relationship-
  derivation engine reads its rule tables from — roots-independent, so no ``params`` data
  is needed, but its construction still lives at the composition root.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.derivation.derived_relationships import evaluate_candidates as derive_relationship_candidates
from src.application.derivation.types import CandidateSet, ModelQuery
from src.application.derivation.viewpoint_execution import evaluate_candidates
from src.config.viewpoints_settings import (
    viewpoints_derivation_max_hops,
    viewpoints_derivation_max_relationships,
    viewpoints_execution_default_entity_limit_mcp,
    viewpoints_execution_max_entities,
    viewpoints_execution_timeout_seconds,
)
from src.domain.viewpoints.view_derivations import SourceModelSnapshot
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.viewpoint_declarations import load_effective_viewpoint_catalog
from src.infrastructure.viewpoints_snapshot import configured_registry_snapshot


@runtime_checkable
class _ReadsRepositoryRoots(Protocol):
    """A model query that knows which repository roots it reads — the artifact index does."""

    repo_roots: Sequence[Path]


def _repo_roots(query: ModelQuery) -> list[Path]:
    """The roots this refresh reads: those of the model the caller is querying.

    Never roots stated in the derivation's parameters. Parameters are stored with the diagram, and a
    root stated there is a path on the machine that authored it: read back on another checkout it
    names a directory that is not there, or another repository. The strategy declares the parameter
    unstored, and a query that cannot say what it reads is refused here.
    """
    if not isinstance(query, _ReadsRepositoryRoots):
        raise TypeError("viewpoint_execution refreshes against a model query that states its repository roots")
    return list(query.repo_roots)


def viewpoint_execution_derive(
    params: dict[str, object],
    snapshot: SourceModelSnapshot,
    query: ModelQuery,
) -> CandidateSet:
    roots = _repo_roots(query)
    read_access = ArtifactRepository(shared_artifact_index(roots), scope=UNRESTRICTED)
    runtime_catalogs = process_runtime_catalogs()
    return evaluate_candidates(
        params,
        catalog=load_effective_viewpoint_catalog(roots),
        read_access=read_access,
        registries=configured_registry_snapshot(runtime_catalogs, roots),
        max_entities=viewpoints_execution_max_entities(),
        default_limit=viewpoints_execution_default_entity_limit_mcp(),
        timeout_seconds=viewpoints_execution_timeout_seconds(),
    )


def derived_relationships_derive(
    params: dict[str, object],
    snapshot: SourceModelSnapshot,
    query: ModelQuery,
) -> CandidateSet:
    return derive_relationship_candidates(
        params,
        read_access=query,
        catalog=process_runtime_catalogs().module_catalog,
        default_max_hops=viewpoints_derivation_max_hops(),
        max_relationships=viewpoints_derivation_max_relationships(),
    )
