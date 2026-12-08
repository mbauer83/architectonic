"""Admin-mode connection writes (enterprise repo). See admin_ops for the boundary contract."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier

from .boundary import assert_enterprise_write_root, modification_stamp
from .connection import (
    _build_content as _build_conn_content,
)
from .connection import (
    _canonical_entity_id,
    _resolve_outgoing_path,
    _validate_inputs,
)
from .connection import (
    _write_and_verify as _write_and_verify_conn,
)
from .connection_delete import ConnectionRemovalResult, delete_connection_from_the_model
from .types import WriteResult

__all__ = ["admin_add_connection", "admin_remove_connection"]


def admin_add_connection(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    source_entity: str,
    connection_type: str,
    target_entity: str,
    description: str | None,
    version: str,
    status: str,
    last_updated: str | None,
    dry_run: bool,
) -> WriteResult:
    assert_enterprise_write_root(repo_root)
    _validate_inputs(registry, connection_type, source_entity, target_entity)
    source_entity = _canonical_entity_id(registry, source_entity)
    target_entity = _canonical_entity_id(registry, target_entity)

    outgoing_path = _resolve_outgoing_path(registry, source_entity)
    conn_id = f"{connection_type} → {target_entity}"
    content = _build_conn_content(
        outgoing_path, source_entity, connection_type, target_entity,
        description, version, status, last_updated or modification_stamp(),
    )

    if dry_run:
        return WriteResult(
            wrote=False, path=outgoing_path, artifact_id=conn_id, content=content, warnings=[], verification=None
        )

    result = _write_and_verify_conn(
        outgoing_path, content, verifier, source_entity, connection_type, target_entity
    )
    if result.wrote:
        clear_repo_caches(outgoing_path)
    return result


def admin_remove_connection(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    source_entity: str,
    target_entity: str,
    connection_type: str,
    dry_run: bool,
) -> ConnectionRemovalResult:
    """Delete an enterprise relation from the model, as an engagement's is deleted
    (`delete_connection_from_the_model`): the enterprise diagrams drawing it are redrawn without it in the same
    write, and an engagement diagram drawing it refuses the deletion, naming it (B201)."""
    return delete_connection_from_the_model(
        repo_root=repo_root, registry=registry, verifier=verifier, clear_repo_caches=clear_repo_caches,
        source_entity=source_entity, target_entity=target_entity, connection_type=connection_type,
        dry_run=dry_run, assert_write_root=assert_enterprise_write_root,
    )
