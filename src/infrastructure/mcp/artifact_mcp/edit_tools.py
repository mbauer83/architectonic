"""MCP tool definitions for editing entities, connections, and diagrams."""

from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.infrastructure.advice_wire import AcceptedAdviceEntry, acknowledgements
from src.infrastructure.mcp.artifact_mcp import edit_tool_descriptions as descriptions
from src.infrastructure.mcp.artifact_mcp.context import authoritative_callbacks_for, expand_artifact_id
from src.infrastructure.mcp.artifact_mcp.diagram_edit_tool import artifact_edit_diagram
from src.infrastructure.mcp.artifact_mcp.edit_support import (
    _finalize_authoritative_write,
    _require_registry,
    _resolve,
    served_repository,
)
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE
from src.infrastructure.write import artifact_write_ops

__all__ = [
    "_finalize_authoritative_write",
    "_require_registry",
    "_resolve",
    "artifact_edit_connection",
    "artifact_edit_connection_associations",
    "artifact_edit_diagram",
    "artifact_edit_entity",
    "register_edit_tools",
    "served_repository",
]


def artifact_edit_entity(
    *,
    artifact_id: str,
    name: str | None = None,
    summary: str | None = None,
    properties: dict[str, object] | None = None,
    attribute_types: dict[str, str] | None = None,
    notes: str | None = None,
    keywords: list[str] | None = None,
    specializations: list[str] | None = None,
    accepted_advice: list[AcceptedAdviceEntry] | None = None,
    version: str | None = None,
    status: str | None = None,
    group: str | None = None,
    dry_run: bool = True,
    repo_root: str | None = None,
) -> dict[str, object]:
    root, registry, verifier = _resolve(repo_root, need_registry=True)
    registry = _require_registry(registry)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(root)
    artifact_id = expand_artifact_id(registry, artifact_id)

    kwargs: dict[str, Any] = {
        k: v for k, v in (
            ("name", name), ("summary", summary), ("properties", properties),
            ("attribute_types", attribute_types),
            ("notes", notes), ("keywords", keywords),
            ("specializations", specializations),
            ("accepted_advice", acknowledgements(accepted_advice)),
            ("version", version), ("status", status), ("group", group),
        ) if v is not None
    }

    result = artifact_write_ops.edit_entity(
        repo_root=root,
        registry=registry,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        repo=served_repository(repo_root),
        dry_run=dry_run,
        **kwargs,
    )
    return _finalize_authoritative_write(dry_run, result, mutation_context)


_EDIT_CONN_UNSET = object()


def artifact_edit_connection(
    *,
    source_entity: str,
    target_entity: str,
    connection_type: str,
    operation: str = "update",
    description: str | None = None,
    src_multiplicity: str | None = None,
    tgt_multiplicity: str | None = None,
    specializations: list[str] | None = None,
    metadata: dict[str, object] | None = None,
    dry_run: bool = True,
    repo_root: str | None = None,
) -> dict[str, object]:
    """Edit or remove a connection.

    For operation='update': description, src_multiplicity, tgt_multiplicity, specializations,
    metadata are applied. Pass "" for a multiplicity or [] for specializations to remove them; omit
    (None) to preserve it. metadata REPLACES the schema-declared per-connection attributes
    wholesale; pass {} to clear them.
    """
    root, registry, verifier = _resolve(repo_root, need_registry=True)
    registry = _require_registry(registry)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(root)
    source_entity = expand_artifact_id(registry, source_entity)
    target_entity = expand_artifact_id(registry, target_entity)

    if operation == "remove":
        removed = artifact_write_ops.delete_connection_from_the_model(
            repo_root=root,
            registry=registry,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            source_entity=source_entity,
            target_entity=target_entity,
            connection_type=connection_type,
            dry_run=dry_run,
        )
        return {
            **_finalize_authoritative_write(dry_run, removed, mutation_context),
            "redrawn_diagrams": [
                {"artifact_id": diagram.artifact_id, "name": diagram.name} for diagram in removed.redrawn_diagrams
            ],
        }
    else:
        from src.infrastructure.write.artifact_write.connection_edit import _UNSET

        result = artifact_write_ops.edit_connection(
            repo_root=root,
            registry=registry,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            source_entity=source_entity,
            target_entity=target_entity,
            connection_type=connection_type,
            description=description if description is not None else _UNSET,
            src_multiplicity=src_multiplicity if src_multiplicity is not None else _UNSET,
            tgt_multiplicity=tgt_multiplicity if tgt_multiplicity is not None else _UNSET,
            specializations=specializations if specializations is not None else _UNSET,
            metadata=metadata if metadata is not None else _UNSET,
            dry_run=dry_run,
        )
    return _finalize_authoritative_write(dry_run, result, mutation_context)




def artifact_edit_connection_associations(
    *,
    source_entity: str,
    connection_type: str,
    target_entity: str,
    add_entities: list[str] | None = None,
    remove_entities: list[str] | None = None,
    dry_run: bool = True,
    repo_root: str | None = None,
) -> dict[str, object]:
    """Add or remove second-order association entity IDs from a connection."""
    root, registry, verifier = _resolve(repo_root, need_registry=True)
    registry = _require_registry(registry)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(root)
    source_entity = expand_artifact_id(registry, source_entity)
    target_entity = expand_artifact_id(registry, target_entity)
    from src.infrastructure.write.artifact_write.connection_edit import edit_connection_associations

    result = edit_connection_associations(
        repo_root=root,
        registry=registry,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        source_entity=source_entity,
        connection_type=connection_type,
        target_entity=target_entity,
        add_entities=add_entities,
        remove_entities=remove_entities,
        dry_run=dry_run,
    )
    return _finalize_authoritative_write(dry_run, result, mutation_context)


def register_edit_tools(mcp: MCPServer) -> None:
    from src.infrastructure.mcp.artifact_mcp.delete_tools import register_delete_tools  # noqa: PLC0415
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool  # noqa: PLC0415

    register_mutation_tool(
        mcp,
        artifact_edit_entity,
        name="artifact_edit_entity",
        title="Artifact Write: Edit Entity",
        description=descriptions.EDIT_ENTITY_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_edit_connection,
        name="artifact_edit_connection",
        title="Artifact Write: Edit/Remove Connection",
        description=descriptions.EDIT_CONNECTION_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_edit_diagram,
        name="artifact_edit_diagram",
        title="Artifact Write: Edit Diagram",
        description=descriptions.EDIT_DIAGRAM_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_edit_connection_associations,
        name="artifact_edit_connection_associations",
        title="Artifact Write: Edit Connection Associations",
        description=descriptions.EDIT_CONNECTION_ASSOCIATIONS_DESCRIPTION,
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    register_delete_tools(mcp)
