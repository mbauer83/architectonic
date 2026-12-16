"""Bulk create/edit execution for MCP write tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.application.verification.artifact_verifier import ArtifactRegistry
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp.context import authoritative_callbacks_for
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.write.artifact_write.batch_transaction import (
    BatchCommitResult,
    commit_staged_repo,
    create_staging_repo,
    staged_write_guard,
)
from src.infrastructure.write.artifact_write.diagram_reconcile import reconcile_diagrams
from src.infrastructure.write.operation_registry import operation_registry

from .common import (
    CHANGE_SET_OPS,
    KNOWN_OPS,
    normalize_staged_result,
    resolve_root,
    stage_batch_verification,
    unexecuted_batch_verification,
    unknown_item_fields,
)
from .diagram_refs import collect_bulk_write_auto_sync_diagram_ids
from .document_apply import apply_create_documents
from .refused_items import RefusedItems
from .staged_state import staged_registry, staged_store
from .write_apply import (
    apply_add_connections,
    apply_create_entities,
    apply_edits,
)
from .write_payload import BulkWriteDetail, build_write_payload, shape_payload
from .write_refusals import (
    mark_batch_aborted_by_item_failure,
    mark_verification_failure,
    unknown_op_items,
)

__all__ = ["CHANGE_SET_OPS", "KNOWN_OPS", "artifact_bulk_write", "write_batch"]

#: The stages a batch is applied in, whatever order its items were listed in. Entities first, so a
#: document, a connection or a diagram may name one the batch creates; documents before connections,
#: since a document's references are resolved when it is created; edits after every create; diagrams
#: after the model they draw; removals last — a diagram, a document and a connection before the
#: entity they name, so that an entity's removal is refused only for what the batch leaves naming it.
_STAGES: tuple[frozenset[str], ...] = (
    frozenset({"create_entity"}),
    frozenset({"create_document"}),
    frozenset({"add_connection"}),
    frozenset({"edit_entity", "edit_connection", "edit_document"}),
    frozenset({"create_diagram", "edit_diagram"}),
    frozenset({"delete_diagram", "delete_document", "delete_connection"}),
    frozenset({"delete_entity"}),
)


def artifact_bulk_write(
    *,
    items: list[dict[str, Any]],
    dry_run: bool = True,
    repo_root: str | None = None,
    idempotency_key: str | None = None,
    auto_sync_diagrams: bool = False,
    detail: BulkWriteDetail = "summary",
) -> dict[str, object]:
    return write_batch(
        items=items, accepted_ops=KNOWN_OPS, tool_name="artifact_bulk_write", dry_run=dry_run,
        repo_root=repo_root, idempotency_key=idempotency_key, auto_sync_diagrams=auto_sync_diagrams,
        detail=detail,
    )


def write_batch(
    *,
    items: list[dict[str, Any]],
    accepted_ops: frozenset[str],
    tool_name: str,
    dry_run: bool,
    repo_root: str | None,
    idempotency_key: str | None = None,
    auto_sync_diagrams: bool = False,
    detail: BulkWriteDetail = "summary",
) -> dict[str, object]:
    """Stage *items*, verify the repository as a whole, and commit all of them or none."""
    operation, reused_result = operation_registry.begin(
        tool_name=tool_name, idempotency_key=idempotency_key, item_count=len(items),
    )

    # `detail` shapes the reply and nothing else, so a replayed batch is re-shaped rather than
    # re-run: an idempotency key names one logical batch, not one level of detail.
    if isinstance(reused_result, dict):
        return shape_payload(reused_result, detail)

    live_root = resolve_root(repo_root)
    indexed = list(enumerate(items))
    ent, doc, con, edits, diagrams, detach, removals = (
        [(index, item) for index, item in indexed if item.get("op") in stage] for stage in _STAGES
    )
    unknown = [
        (index, item)
        for index, item in indexed
        if item.get("op") not in accepted_ops or unknown_item_fields(item)
    ]
    if unknown:
        payload = build_write_payload(
            items=unknown_op_items(
                indexed=indexed,
                unknown=unknown,
                dry_run=dry_run,
                operation_id=operation.operation_id,
            ),
            ref_map={},
            operation_id=operation.operation_id,
            dry_run=dry_run,
            committed=False,
            batch_verification=unexecuted_batch_verification(),
        )
        operation_registry.complete(operation.operation_id, payload)
        return shape_payload(payload, detail)

    staging_dir, staged_root = create_staging_repo(live_root)
    try:
        payload = _execute_staged(
            indexed=indexed,
            creates_ent=ent,
            creates_doc=doc,
            creates_con=con,
            edits=[*edits, *diagrams, *detach],
            removals=removals,
            staged_root=staged_root,
            live_root=live_root,
            dry_run=dry_run,
            auto_sync_enabled=auto_sync_diagrams,
            operation_id=operation.operation_id,
        )
        operation_registry.complete(operation.operation_id, payload)
        return shape_payload(payload, detail)
    finally:
        staging_dir.cleanup()


def _execute_staged(
    *,
    indexed: list[tuple[int, dict[str, Any]]],
    creates_ent: list[tuple[int, dict[str, Any]]],
    creates_doc: list[tuple[int, dict[str, Any]]],
    creates_con: list[tuple[int, dict[str, Any]]],
    edits: list[tuple[int, dict[str, Any]]],
    removals: list[tuple[int, dict[str, Any]]],
    staged_root: Path,
    live_root: Path,
    dry_run: bool,
    auto_sync_enabled: bool,
    operation_id: str,
) -> dict[str, object]:
    operation_registry.set_phase(operation_id, "apply")
    from .common import temp_repo_callbacks

    clear_repo_caches, changed_paths = temp_repo_callbacks(staged_root)
    # A diagram the batch draws is joined to its picture through the batch's stage as it stands.
    with staged_store(
        live_root=live_root, staged_root=staged_root, touched_paths=changed_paths,
    ).drawing_its_diagrams():
        ref_map: dict[str, str] = {}
        results: dict[int, dict[str, object]] = {}
        # Every item is tried: a refused one stops the commit, not the report of what else is refused.
        refused = RefusedItems()

        def current_registry() -> ArtifactRegistry:
            return staged_registry(live_root=live_root, staged_root=staged_root, touched_paths=changed_paths)

        with staged_write_guard(staged_root):
            apply_create_entities(
                creates_ent, ref_map=ref_map, results=results, clear_repo_caches=clear_repo_caches,
                staged_root=staged_root, dry_run=dry_run, operation_id=operation_id, refused=refused,
            )
            apply_create_documents(
                creates_doc, ref_map=ref_map, results=results, clear_repo_caches=clear_repo_caches,
                staged_root=staged_root, dry_run=dry_run, operation_id=operation_id, refused=refused,
                current_registry=current_registry,
            )
            apply_add_connections(
                creates_con, ref_map=ref_map, results=results, clear_repo_caches=clear_repo_caches,
                staged_root=staged_root, dry_run=dry_run, operation_id=operation_id, refused=refused,
                current_registry=current_registry,
            )
            apply_edits(
                edits, ref_map=ref_map, results=results, clear_repo_caches=clear_repo_caches,
                staged_root=staged_root, dry_run=dry_run, operation_id=operation_id, refused=refused,
                current_registry=current_registry,
            )
            # Last: an entity is removed only once the connections the batch removes from it are gone.
            apply_edits(
                removals, ref_map=ref_map, results=results, clear_repo_caches=clear_repo_caches,
                staged_root=staged_root, dry_run=dry_run, operation_id=operation_id, refused=refused,
                current_registry=current_registry,
            )

        committed, verification = False, unexecuted_batch_verification()
        if refused:
            mark_batch_aborted_by_item_failure(
                indexed=indexed, results=results, dry_run=dry_run, operation_id=operation_id
            )
            verification = _findings_in_what_was_staged(staged_root, live_root, changed_paths)
        else:
            committed, verification = _sync_verify_and_commit(
                indexed=indexed,
                results=results,
                staged_root=staged_root,
                live_root=live_root,
                dry_run=dry_run,
                auto_sync_enabled=auto_sync_enabled,
                clear_repo_caches=clear_repo_caches,
                changed_paths=changed_paths,
                operation_id=operation_id,
            )

        applied = [
            normalize_staged_result(
                results[index],
                staged_root=staged_root,
                live_root=live_root,
                dry_run=dry_run,
                committed=committed,
            )
            for index in range(len(indexed))
        ]
        return build_write_payload(
            items=applied,
            ref_map=ref_map,
            operation_id=operation_id,
            dry_run=dry_run,
            committed=committed,
            batch_verification=verification,
        )


def _findings_in_what_was_staged(staged_root: Path, live_root: Path, changed_paths: set[Path]) -> dict[str, object]:
    """What verifying the staged items finds in a batch an item was refused in: findings, never a verdict.

    Some refusals are only the verifier's to make — a property the attribute schema refuses on a created
    entity, say — and a batch stopped by an item used to hide them until that item was fixed. The items a
    refused one stopped were never staged, so nothing here is found for their absence. Not valid whatever
    is found: the batch was refused. Not executed where nothing was staged to read.
    """
    if not changed_paths:
        return unexecuted_batch_verification()
    found = stage_batch_verification(
        staged_root, changed_paths=changed_paths, directly_changed_paths=changed_paths, live_root=live_root,
    )
    return {**found, "valid": False}


def _sync_verify_and_commit(
    *,
    indexed: list[tuple[int, dict[str, Any]]],
    results: dict[int, dict[str, object]],
    staged_root: Path,
    live_root: Path,
    dry_run: bool,
    auto_sync_enabled: bool,
    clear_repo_caches,
    changed_paths: set[Path],
    operation_id: str,
) -> tuple[bool, dict[str, object]]:
    """Whether the batch was committed, and what verifying it as a whole found either way."""
    reconciled: set[Path] = set()
    if auto_sync_enabled:
        operation_registry.set_phase(operation_id, "sync_diagrams")
        auto_sync_diagram_ids = collect_bulk_write_auto_sync_diagram_ids(
            staged_root,
            items=[item for _index, item in indexed],
            results=results,
            registry=staged_registry(
                live_root=live_root,
                staged_root=staged_root,
                touched_paths=changed_paths,
            ),
        )

        reconcile_diagrams(
            repo_root=staged_root,
            verifier=build_artifact_verifier(
                staged_registry(
                    live_root=live_root,
                    staged_root=staged_root,
                    touched_paths=changed_paths,
                ),
                catalogs=process_runtime_catalogs(),
            ),
            clear_repo_caches=clear_repo_caches,
            diagram_ids=auto_sync_diagram_ids,
            # Into the stage on a dry run as well, as the deletion batch does: the dry run is the write,
            # published nowhere. Reconciled as a dry run, nothing was written into the stage, and the
            # verification below refused the diagrams as still recording what the batch removed.
            dry_run=False,
            reconciled=reconciled,
            store_factory=lambda: staged_store(
                live_root=live_root,
                staged_root=staged_root,
                touched_paths=changed_paths,
            ),
        )

    operation_registry.set_phase(operation_id, "verify")
    verification = stage_batch_verification(
        staged_root,
        changed_paths={*changed_paths, *reconciled},
        directly_changed_paths=changed_paths,
        live_root=live_root,
    )
    if not verification["valid"]:
        mark_verification_failure(indexed=indexed, results=results, dry_run=dry_run, operation_id=operation_id)
        return False, verification
    if dry_run:
        return False, verification

    operation_registry.set_phase(operation_id, "update_index")
    mutation_context, _live_clear = authoritative_callbacks_for(live_root)

    def rebuild_index(commit_result: BatchCommitResult) -> None:
        for path in [*commit_result.changed_paths, *commit_result.deleted_paths]:
            mutation_context.record_changed(path)
        mutation_context.finalize()

    commit_staged_repo(
        live_root=live_root,
        staged_root=staged_root,
        touched_paths=changed_paths,
        rebuild_index=rebuild_index,
    )
    return True, verification
