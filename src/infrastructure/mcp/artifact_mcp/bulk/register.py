"""MCPServer registration for bulk write/delete tools."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.infrastructure.mcp.retired_argument_names import still_accepted
from src.infrastructure.mcp.tool_annotations import (
    DESTRUCTIVE_LOCAL_WRITE,
    READ_ONLY,
)

from .delete import artifact_bulk_delete
from .operations import artifact_get_operation
from .write import artifact_bulk_write


def register(mcp: MCPServer) -> None:
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool  # noqa: PLC0415

    register_mutation_tool(
        mcp,
        artifact_bulk_write,
        name="artifact_bulk_write",
        title="Artifact Write: Bulk Create/Edit",
        description=(
            "Change the model, the documents about it and the diagrams that draw it in one "
            "transaction: every item is staged, the repository is verified as a whole, and all of "
            "them are written or none. Every item is tried, so one answer names each item that is "
            "refused; an item naming what a refused item would have created says which item it "
            "waits on. Items are applied in stages, whatever order they are listed "
            "in: entity creates, document creates, connection adds, edits, diagram creates and "
            "edits, then removals (diagrams, documents and connections before entities).\n"
            "op values: create_entity (artifact_type, name), "
            "create_document (doc_type, title), "
            "add_connection (source_entity, connection_type, target_entity), "
            "edit_entity (artifact_id), "
            "edit_connection (source_entity, target_entity, connection_type, operation=update|remove), "
            "edit_document (artifact_id; replaces the body whole — edit one section with "
            "artifact_edit_document), "
            "create_diagram (diagram_type, name, puml — the body is stated; to generate one from "
            "a selection use artifact_create_diagram), "
            "edit_diagram (artifact_id; no auto-sync or binding modes), "
            "delete_entity (artifact_id; refused while anything the batch leaves still names it), "
            "delete_connection (source_entity, connection_type, target_entity), "
            "delete_document (artifact_id), delete_diagram (artifact_id). "
            "All other fields match the corresponding single-item tools; a field an op does not "
            "take is refused.\n"
            "To name something created in the same batch: set '_ref':'<alias>' on its create item, "
            "then use '$ref:<alias>' as source_entity, target_entity or artifact_id in a later item — "
            "the backend substitutes the assigned artifact_id.\n"
            "For removals with cascade planning (connections and diagrams removed for you), use "
            "artifact_bulk_delete.\n"
            "Optional auto_sync_diagrams=true reconciles affected diagrams after entity renames and "
            "connection removals before final verification.\n"
            "Returns one object for the batch: operation_id, dry_run, committed, item_count, "
            "failed_count, counts (items per op), refs (every '_ref' alias against the artifact_id it "
            "was allocated), batch_verification, and items.\n"
            "batch_verification is what verifying the staged batch as a whole found, stated once "
            "rather than per item: valid, executed (false when an item failed first, so nothing "
            "was verified), counts (files, valid_files, invalid_files, errors, warnings) and "
            "results — every file with a finding (path, file_type, valid, issues with severity, "
            "code, message, location). valid=false refuses the whole batch and each item's error "
            "points here; valid=true can still carry warnings. It is the same in every "
            "detail and on a dry run, which is how to see what a batch would be refused "
            "for before writing it.\n"
            "detail controls how much 'items' carries — 'summary' (default) lists only items "
            "with a warning or an error, so a clean fifty-item batch answers with its refs and counts; "
            "'full' lists every item in input order (op, artifact_id, path, wrote, verification, "
            "warnings?, error?); 'ids' lists none, leaving refs and counts alone. Read the aliases off "
            "'refs' rather than correlating by position — the auto-sort makes input order a weak "
            "contract. Optional idempotency_key reuses a prior completed result for the same logical "
            "batch, re-shaped to the detail this call asked for. "
            "A dry run at detail='full' shows each item's file as the staged batch leaves it: "
            "'content' for a new file, 'diff' (unified, against the stored file) for one that exists; "
            "a real write and the compact details carry neither. "
            + still_accepted("return_mode") +
            "dry_run=true previews without writing. "
            "Accepts both full (PREFIX@epoch.random.slug) and short (PREFIX@epoch.random) artifact IDs."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_bulk_delete,
        name="artifact_bulk_delete",
        title="Artifact Write: Bulk Delete",
        description=(
            "Batch destructive operations with dependency-aware planning and final repository verification. "
            "Supported ops: delete_entity (artifact_id), "
            "delete_connection (source_entity, connection_type, target_entity), "
            "delete_document (artifact_id), delete_diagram (artifact_id). "
            "The batch is preflighted as a whole before any live deletes occur. "
            "Optional auto_sync_diagrams=true reconciles dependent diagrams instead of requiring "
            "explicit delete_diagram items when references become stale. Empty diagrams are removed. "
            "Connections are removed before dependent entity deletes; diagrams/documents are removed before entities; "
            "the tool returns per-item results plus a batch_verification summary and operation_id. "
            "Optional idempotency_key reuses a prior completed result for the same logical batch. "
            "Accepts both full (PREFIX@epoch.random.slug) and short (PREFIX@epoch.random) artifact IDs. "
            "Stages the whole batch in a repo copy and verifies before committing — for a single "
            "item with no cascade, artifact_delete_entity/artifact_delete_diagram/"
            "artifact_delete_document are cheaper (no full-repo staging copy)."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )

    mcp.tool(
        name="artifact_get_operation",
        title="Artifact Write: Get Operation Status",
        description=(
            "Return the latest recorded status, phase, timestamps, error, and final result for a prior "
            "bulk operation by operation_id."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_get_operation)
