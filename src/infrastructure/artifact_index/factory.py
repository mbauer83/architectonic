from __future__ import annotations

from pathlib import Path

from src.application.artifacts.scoped_store import read_through
from src.application.artifacts.visibility import reader_scope
from src.application.ports import ArtifactStorePort, ReadableArtifactStore
from src.domain.ontology_representation.artifact_types import RepoMount

from .bootstrap import get_combined_index, get_shared_index, held_shared_index, normalize_mounts
from .service import ArtifactIndex


def combined_artifact_index(engagement_root: Path, enterprise_root: Path) -> ReadableArtifactStore:
    return get_combined_index(ArtifactIndex, engagement_root, enterprise_root)


def mutable_artifact_index(repo_root: Path) -> ArtifactStorePort:
    return get_shared_index(ArtifactIndex, repo_root)


def held_artifact_index(repo_root: Path) -> ArtifactStorePort | None:
    """`mutable_artifact_index`, where this process holds one already; None, building nothing, where not."""
    return held_shared_index(repo_root)


def shared_artifact_index(repo_root: Path | list[Path] | list[RepoMount]) -> ReadableArtifactStore:
    mounts = normalize_mounts(repo_root)
    if len(mounts) != 2:
        return get_shared_index(ArtifactIndex, mounts)
    engagement = next((m.root for m in mounts if m.scope == "engagement"), mounts[0].root)
    enterprise = next((m.root for m in mounts if m.scope == "enterprise"), mounts[1].root)
    if engagement == enterprise:
        raise ValueError("Combined artifact index requires distinct engagement and enterprise roots")
    return combined_artifact_index(engagement, enterprise)


def shared_artifact_index_as_read(repo_root: Path | list[Path] | list[RepoMount]) -> ReadableArtifactStore:
    """The shared index as the current unit of work's reader reads it (`reader_scope`): everything for the
    system's own work, and for a principal only what their scope admits — so a lookup made on their behalf
    finds nothing they may not read, as it finds nothing that does not exist."""
    return read_through(shared_artifact_index(repo_root), reader_scope())
