"""Patch a diagram from MCP — `PATCH /api/diagrams/{id}` over the same application of the patch."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from pydantic import Field

from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.diagram_part_wire import DiagramPartCommand
from src.infrastructure.diagram_patch import DiagramPatch, patch_diagram
from src.infrastructure.mcp.artifact_mcp.context import (
    authoritative_callbacks_for,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool
from src.infrastructure.mcp.artifact_mcp.write._common import _out
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE

PATCH_DIAGRAM_DESCRIPTION = (
    "Change part of a diagram and leave the rest as stored. Every argument is a delta — none states a whole "
    "set (artifact_edit_diagram and artifact_replace_diagram do that) — and what no argument names is kept: "
    "elements, relations, bindings, boxes, layout. "
    "parts, for a diagram drawn from its own elements (sequence, activity, data-type, …): commands applied in "
    "order to the stored content under the type's rules — {op: 'diagram.part.edit', node, fields} sets fields of "
    "an element or of a connection by its id (a field given as null is removed); 'diagram.part.create' {node, "
    "kind, fields, ends: [{connection, node, link, direction?}], at: {after | index}} adds one, with the "
    "connections it needs (a message's seq-from and seq-to, a step's step-in-lane); 'diagram.part.remove' {node, "
    "resolution?: {choice, to?}}; 'diagram.part.move' {node, at?, ends?}; 'diagram.part.connect' {link, "
    "connection, source, target, fields} and 'diagram.part.disconnect' {link}; 'diagram.subpart.create' / "
    "'edit' / 'remove' / 'move' {node, collection, part | item, …} for a part inside an element (an attribute, a "
    "literal). The kinds, fields and connection types are the diagram type's (artifact_authoring_guidance "
    "diagram_type=…); ids are those artifact_query_read_artifact answers (section='diagram_entities' / "
    "'connections'), and a new element's id is yours to choose. An id the diagram does not hold, or a removal "
    "that would leave a reference to nothing, is refused naming the ids and, for a removal, the choices. "
    "add_entity_ids / remove_entity_ids / add_connection_ids / remove_connection_ids, for a diagram drawn from "
    "the model: the body is regenerated with them. A removed element takes the relations it was an end of "
    "(answered as removed_connection_ids), its place in the diagram's boxes, and what diagram-entities states "
    "of its drawings (its occurrence items, their display_labels and display_icons); an added relation needs "
    "both ends drawn. An id the diagram does not draw, or the model does not hold, is refused. "
    "set_bindings: a binding whose id the diagram holds replaces that binding, any other is added; "
    "remove_binding_ids takes bindings away. "
    "layout_patch, for a type arranged on the canvas: entries of the layout to change in the same write, as "
    "artifact_arrange_diagram takes them ({elements | boxes | relations | z: {key: {value, based_on?} | null}}, "
    "keys as artifact_query_diagram_layout names them). They apply to the stored layout, which then drops what "
    "names something the diagram no longer holds and places what the parts added; layout_automatic=true sets "
    "the stored layout aside first. Stated with parts or alone, not with members or bindings. "
    "base_revision: the `revision` artifact_query_read_artifact answers (detail='full' or a section), as "
    "read. A diagram changed since is not patched: the patch is refused, naming what changed, as "
    "artifact_replace_diagram refuses; omitted, the patch applies to whatever the diagram holds now. "
    "The result is verified and drawn as every diagram write is; dry_run (default true) answers the same "
    "refusals and the diff, and writes nothing. artifact_id: full or short form."
)


def artifact_patch_diagram(
    *,
    artifact_id: Annotated[str, Field(description="The diagram's id, in either spelling.")],
    parts: list[DiagramPartCommand] | None = None,
    add_entity_ids: list[str] | None = None,
    remove_entity_ids: list[str] | None = None,
    add_connection_ids: list[str] | None = None,
    remove_connection_ids: list[str] | None = None,
    set_bindings: list[dict[str, Any]] | None = None,
    remove_binding_ids: list[str] | None = None,
    layout_patch: LayoutPatch | None = None,
    layout_automatic: bool = False,
    base_revision: str | None = None,
    dry_run: bool = True,
    repo_root: Annotated[
        str | None, Field(description="The engagement repository; the active one when omitted.")
    ] = None,
) -> dict[str, object]:
    roots = resolve_repo_roots(repo_scope="engagement", repo_root=repo_root, repo_preset=None, enterprise_root=None)
    key = roots_key(roots)
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)
    patch = DiagramPatch(
        parts=parts or [], add_entity_ids=add_entity_ids or [], remove_entity_ids=remove_entity_ids or [],
        add_connection_ids=add_connection_ids or [], remove_connection_ids=remove_connection_ids or [],
        set_bindings=set_bindings or [], remove_binding_ids=remove_binding_ids or [],
        layout_patch=layout_patch, layout_automatic=layout_automatic, base_revision=base_revision, dry_run=dry_run,
    )
    store = repo_cached(key)
    patched = patch_diagram(
        artifact_id, patch, root=roots[0], catalogs=process_runtime_catalogs(), store=store,
        verifier=verifier_for(key, include_registry=True), clear_repo_caches=clear_repo_caches, served=store,
    )
    if patched.written.wrote and not dry_run:
        mutation_context.finalize()
    return {**_out(patched.written, roots=roots, dry_run=dry_run),
            "removed_connection_ids": patched.removed_connection_ids}


def register_patch_tools(mcp: MCPServer) -> None:
    register_mutation_tool(
        mcp, artifact_patch_diagram, name="artifact_patch_diagram", title="Artifact Write: Patch Diagram",
        description=PATCH_DIAGRAM_DESCRIPTION, annotations=DESTRUCTIVE_LOCAL_WRITE, structured_output=True,
    )
