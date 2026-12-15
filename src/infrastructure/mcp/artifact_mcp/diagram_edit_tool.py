"""The MCP tool that edits a diagram: one call that states a body, a membership, a binding mode or a sync.

Three things a call may be, decided here and nowhere below: a binding mode (`_diagram_binding_modes`), a
sync that regenerates the body from what is stored and takes nothing else (`refresh_diagram`), or an edit —
whose picture, where it states membership, groupings, options or labels without a body, is drawn first by
the one function every surface uses (`drawn_for_edit`) and stored by the same write (`edit_diagram`).
"""

from typing import Any, Final, Literal

from src.infrastructure.mcp.artifact_mcp.context import (
    authoritative_callbacks_for,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.edit_support import _finalize_authoritative_write, served_repository
from src.infrastructure.mcp.artifact_mcp.write._common import also_said
from src.infrastructure.write import artifact_write_ops
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.diagram_recorded_entities import removed_from_the_record

PUML_AUTO_SYNC: Final[Literal["auto-sync"]] = "auto-sync"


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
    if boxes is not None:
        kwargs["boxes_handed_over"] = boxes.handed_over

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
    out = also_said(out, after=drawing.notices, roots=mutation_context.repo_roots)
    # What a new body stopped drawing and the edit therefore took off the diagram's record.
    removed_entities, removed_connections = removed_from_the_record(result)
    if removed_entities or removed_connections:
        out = {**out, "removed_entity_ids": removed_entities, "removed_connection_ids": removed_connections}
    # What the box switches the edit turned did to the groupings: written down, or given back.
    return {**out, **boxes.answer()} if boxes is not None else out
