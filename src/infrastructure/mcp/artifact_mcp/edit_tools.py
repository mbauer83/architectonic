"""MCP tool definitions for editing entities, connections, and diagrams."""

from pathlib import Path
from typing import Any, Final, Literal

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.artifacts.query import ArtifactRepository
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.advice_wire import AcceptedAdviceEntry, acknowledgements
from src.infrastructure.mcp.artifact_mcp import edit_tool_descriptions as descriptions
from src.infrastructure.mcp.artifact_mcp.context import (
    authoritative_callbacks_for,
    expand_artifact_id,
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.write._common import _out
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE
from src.infrastructure.write import artifact_write_ops
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.diagram_recorded_entities import removed_from_the_record

PUML_AUTO_SYNC: Final[Literal["auto-sync"]] = "auto-sync"


def _roots_for(repo_root: str | None) -> list[Path]:
    return resolve_repo_roots(
        repo_scope="engagement",
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=None,
    )


def _resolve(repo_root: str | None, *, need_registry: bool) -> tuple[Path, ArtifactRegistry | None, ArtifactVerifier]:
    roots = _roots_for(repo_root)
    key = roots_key(roots)
    registry = registry_cached(key) if need_registry else None
    verifier = verifier_for(key, include_registry=need_registry)
    return roots[0], registry, verifier


def served_repository(repo_root: str | None) -> "ArtifactRepository":
    """Where an edit of enterprise-owned content records its change instead of writing.

    An edit that lands on a global artifact reference has nowhere to write, and is recorded as a
    change against what the reference stands for. Recording one means reading what is already
    pending, which is what the repository is for — without it the write path can only refuse, which
    is what every edit tool did until this was passed.
    """
    return repo_cached(roots_key(_roots_for(repo_root)))


def _require_registry(registry: ArtifactRegistry | None) -> ArtifactRegistry:
    if registry is None:
        raise RuntimeError("Registry is required for this operation")
    return registry


def _finalize_authoritative_write(
    dry_run: bool,
    result: artifact_write_ops.WriteResult,
    mutation_context,
) -> dict[str, object]:
    if result.wrote and not dry_run:
        mutation_context.finalize()
    return _out(result, roots=mutation_context.repo_roots, dry_run=dry_run)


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


def artifact_edit_diagram(
    *,
    artifact_id: str,
    mode: str | None = None,
    puml: str | Literal["auto-sync"] | None = None,
    name: str | None = None,
    keywords: list[str] | None = None,
    diagram_entities: dict[str, object] | None = None,
    diagram_connections: list[dict[str, object]] | None = None,
    view_derivations: list[dict[str, object]] | None = None,
    bindings: list[dict[str, object]] | None = None,
    version: str | None = None,
    status: str | None = None,
    tlp: str | None = None,
    viewpoint: dict[str, object] | None = None,
    stakeholders: list[str | dict[str, str]] | None = None,
    concerns: list[str | dict[str, str]] | None = None,
    edge_labels: dict[str, str | None] | None = None,
    derivation_id: str | None = None,
    diff: dict[str, object] | None = None,
    base_revision: str | None = None,
    entity_ids: list[str] | None = None,
    connection_ids: list[str] | None = None,
    binding_id: str | None = None,
    authored_groupings: list[dict[str, object]] | None = None,
    group: str | None = None,
    manual_layout: bool | None = None,
    layout: dict[str, object] | None = None,
    rendering_options: dict[str, str] | None = None,
    dry_run: bool = True,
    repo_root: str | None = None,
) -> dict[str, object]:
    roots = resolve_repo_roots(repo_scope="engagement", repo_root=repo_root, repo_preset=None, enterprise_root=None)
    key = roots_key(roots)
    root = roots[0]

    if mode is not None:
        from src.infrastructure.mcp.artifact_mcp._diagram_binding_modes import dispatch_binding_mode  # noqa: PLC0415
        return dispatch_binding_mode(
            mode=mode, artifact_id=artifact_id, root=root, key=key,
            derivation_id=derivation_id, diff=diff, base_revision=base_revision,
            entity_ids=entity_ids, connection_ids_param=connection_ids,
            binding_id=binding_id, dry_run=dry_run,
        )

    verifier = verifier_for(key, include_registry=True)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)
    from src.application.candidate_repository import committed_repository  # noqa: PLC0415
    committed_repo = committed_repository(repo_cached(key))

    if puml == PUML_AUTO_SYNC:
        # `auto-sync` regenerates the body from what is already stored, so it can carry no other
        # edit — with one exception, below. It used to accept them silently and drop them.
        # `authored_groupings=[]` with
        # `puml="auto-sync"` answered `wrote: true` while the regenerated body still held every box
        # it was asked to remove, which is the worst available answer: a refusal is actionable and a
        # false success is not. Refused rather than applied-then-refreshed for the same reason a
        # batch item carrying a field its operation does not accept is refused, not performed
        # differently.
        ignored = sorted(
            name for name, value in (
                ("name", name), ("keywords", keywords), ("diagram_entities", diagram_entities),
                ("diagram_connections", diagram_connections), ("view_derivations", view_derivations),
                ("bindings", bindings), ("version", version), ("status", status), ("tlp", tlp),
                ("viewpoint", viewpoint), ("stakeholders", stakeholders), ("concerns", concerns),
                ("edge_labels", edge_labels), ("authored_groupings", authored_groupings), ("group", group),
                ("manual_layout", manual_layout), ("layout", layout), ("rendering_options", rendering_options),
            ) if value is not None
        )
        if ignored:
            raise ValueError(
                f"puml='auto-sync' regenerates the body from the stored diagram and applies nothing "
                f"else, but {ignored} were supplied and would have been ignored. Make the edit in one "
                f"call and re-sync in a second."
            )
        store = repo_cached(key)
        # The exception: a stated reference set. `entity_ids`/`connection_ids` are a claim about the
        # body rather than an edit to it, and a sync already rewrites those two fields' spellings —
        # so on a hand-drawn diagram, whose body a sync keeps verbatim, this is the only way to
        # correct the lists without resending the drawing. W307 names this route. Where the sync
        # regenerates the body it decides the lists, and the sync refuses a stated set instead of
        # computing over it.
        result = artifact_write_ops.refresh_diagram(
            repo_root=root,
            store=store,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=artifact_id,
            entity_ids=entity_ids,
            connection_ids=connection_ids,
            dry_run=dry_run,
        )
        out = _finalize_authoritative_write(dry_run, result, mutation_context)
        out["removed_entity_ids"] = result.removed_entity_ids
        out["removed_connection_ids"] = result.removed_connection_ids
        out["deleted_diagram"] = result.deleted_diagram
        return out

    # Membership, groupings, options or arrow labels stated without a body: the picture is regenerated from
    # them, composed into this same edit so anything else the call carries still applies. One function for
    # every surface.
    drawing = artifact_write_ops.drawn_for_edit(
        repo_root=root, store=repo_cached(key), verifier=verifier, artifact_id=artifact_id, puml=puml,
        entity_ids=entity_ids, connection_ids=connection_ids, authored_groupings=authored_groupings,
        manual_layout=manual_layout, diagram_entities=diagram_entities, rendering_options=rendering_options,
        edge_labels=edge_labels)
    puml, entity_ids, connection_ids, authored_groupings, boxes = drawing[:5]
    # What a member the stated list leaves out took with it is stored by this same edit, and said.
    diagram_entities = drawing.diagram_entities if drawing.diagram_entities is not None else diagram_entities

    kwargs: dict[str, Any] = {
        k: v for k, v in (
            ("puml", puml), ("name", name), ("keywords", keywords),
            ("diagram_entities", diagram_entities), ("diagram_connections", diagram_connections),
            ("view_derivations", view_derivations), ("bindings", bindings),
            ("version", version), ("status", status), ("tlp", tlp), ("group", group),
            ("viewpoint", viewpoint), ("stakeholders", stakeholders), ("concerns", concerns),
            ("entity_ids_used", entity_ids), ("connection_ids_used", connection_ids),
            ("authored_groupings", authored_groupings),
            ("manual_layout", manual_layout), ("layout", layout), ("rendering_options", rendering_options),
        ) if v is not None
    }
    if edge_labels is not None:
        kwargs["edge_labels"] = edge_labels

    result = artifact_write_ops.edit_diagram(
        assert_write_root=assert_engagement_write_root,
        repo_root=root,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        repo=served_repository(repo_root),
        dry_run=dry_run,
        committed_repo=committed_repo,
        **kwargs,
    )
    out = _finalize_authoritative_write(dry_run, result, mutation_context)
    if drawing.notices:
        said = out.get("warnings")
        out = {**out, "warnings": [*(said if isinstance(said, list) else []), *drawing.notices]}
    # What a new body stopped drawing and the edit therefore took off the diagram's record.
    removed_entities, removed_connections = removed_from_the_record(result)
    if removed_entities or removed_connections:
        out = {**out, "removed_entity_ids": removed_entities, "removed_connection_ids": removed_connections}
    # What the box switches the edit turned did to the groupings: written down, or given back.
    return {**out, **boxes.answer()} if boxes is not None else out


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
