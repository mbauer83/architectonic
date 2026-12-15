"""Execution helpers for staged bulk-write operations."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.application.modeling.edit_field_catalogue import CONTENT, ArtifactKind
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.domain.repository.groups import UNCATEGORIZED
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp.context import expand_artifact_id
from src.infrastructure.mcp.artifact_mcp.write._common import _out
from src.infrastructure.rest.routers._served import without_server_locations
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.write import artifact_write_ops
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root

from .common import resolve_ref, strip_content
from .delete_apply import apply_single_delete
from .refused_items import RefusedItems, awaiting_result, verification_refusal


def error_result(
    op: str,
    exc: Exception,
    *,
    dry_run: bool,
    operation_id: str,
) -> dict[str, object]:
    return {
        "op": op,
        "error": without_server_locations(str(exc)),
        "wrote": False,
        "dry_run": dry_run,
        "operation_id": operation_id,
    }


def apply_create_entities(
    creates_ent: list[tuple[int, dict[str, Any]]],
    *,
    ref_map: dict[str, str],
    results: dict[int, dict[str, object]],
    clear_repo_caches: Callable[[Path], None],
    staged_root: Path,
    dry_run: bool,
    operation_id: str,
    refused: RefusedItems,
) -> None:
    for index, item in creates_ent:
        ref = item.get("_ref")
        try:
            result = artifact_write_ops.create_entity(
                repo_root=staged_root,
                verifier=build_artifact_verifier(None, catalogs=process_runtime_catalogs()),
                clear_repo_caches=clear_repo_caches,
                artifact_type=item["artifact_type"],
                name=item["name"],
                summary=item.get("summary"),
                properties=item.get("properties"),
                attribute_types=item.get("attribute_types"),
                notes=item.get("notes"),
                keywords=item.get("keywords"),
                specializations=item.get("specializations"),
                accepted_advice=item.get("accepted_advice"),
                artifact_id=item.get("artifact_id"),
                version=item.get("version", "0.1.0"),
                status=item.get("status", "draft"),
                group=item.get("group") or UNCATEGORIZED,
                last_updated=None,
                dry_run=False,
            )
            out = strip_content(_out(result, roots=(staged_root,), dry_run=False))
            out["op"] = "create_entity"
            results[index] = out
            if not result.wrote:
                out["error"] = verification_refusal(out)
                refused.refuse(index, item)
            elif ref:
                ref_map[ref] = str(out["artifact_id"])
        except Exception as exc:  # noqa: BLE001
            results[index] = error_result("create_entity", exc, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)


def apply_add_connections(
    creates_con: list[tuple[int, dict[str, Any]]],
    *,
    ref_map: dict[str, str],
    results: dict[int, dict[str, object]],
    clear_repo_caches: Callable[[Path], None],
    staged_root: Path,
    dry_run: bool,
    operation_id: str,
    refused: RefusedItems,
    current_registry: Callable[[], ArtifactRegistry],
) -> None:
    for index, item in creates_con:
        if (awaited := refused.awaited_by(item)) is not None:
            results[index] = awaiting_result("add_connection", awaited, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)
            continue
        try:
            source = resolve_ref(item["source_entity"], ref_map)
            target = resolve_ref(item["target_entity"], ref_map)
            registry = current_registry()
            verifier = build_artifact_verifier(registry, catalogs=process_runtime_catalogs())
            result = artifact_write_ops.add_connection(
                repo_root=staged_root,
                registry=registry,
                verifier=verifier,
                clear_repo_caches=clear_repo_caches,
                source_entity=source,
                connection_type=item["connection_type"],
                target_entity=target,
                description=item.get("description"),
                src_multiplicity=item.get("src_multiplicity"),
                tgt_multiplicity=item.get("tgt_multiplicity"),
                specializations=item.get("specializations"),
                metadata=item.get("metadata"),
                version=item.get("version", "0.1.0"),
                status=item.get("status", "draft"),
                last_updated=None,
                dry_run=False,
            )
            out = strip_content(_out(result, roots=(staged_root,), dry_run=False))
            out["op"] = "add_connection"
            results[index] = out
            if not result.wrote:
                out["error"] = verification_refusal(out)
                refused.refuse(index, item)
        except Exception as exc:  # noqa: BLE001
            results[index] = error_result("add_connection", exc, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)


def apply_edits(
    edits: list[tuple[int, dict[str, Any]]],
    *,
    ref_map: dict[str, str],
    results: dict[int, dict[str, object]],
    clear_repo_caches: Callable[[Path], None],
    staged_root: Path,
    dry_run: bool,
    operation_id: str,
    refused: RefusedItems,
    current_registry: Callable[[], ArtifactRegistry],
) -> None:
    for index, item in edits:
        op = str(item.get("op", ""))
        if (awaited := refused.awaited_by(item)) is not None:
            results[index] = awaiting_result(op, awaited, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)
            continue
        try:
            registry = current_registry()
            verifier = build_artifact_verifier(registry, catalogs=process_runtime_catalogs())
            result = _apply_single_edit(
                item=_with_refs_resolved(item, ref_map),
                op=op,
                registry=registry,
                verifier=verifier,
                clear_repo_caches=clear_repo_caches,
                staged_root=staged_root,
            )
            out = strip_content(_out(result, roots=(staged_root,), dry_run=False))
            out["op"] = op
            results[index] = out
            if not result.wrote:
                out["error"] = verification_refusal(out)
                refused.refuse(index, item)
            elif (ref := item.get("_ref")) and out.get("artifact_id"):
                ref_map[str(ref)] = str(out["artifact_id"])
        except Exception as exc:  # noqa: BLE001
            results[index] = error_result(op, exc, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)


def _with_refs_resolved(item: dict[str, Any], ref_map: dict[str, str]) -> dict[str, Any]:
    """*item* with each `$ref:` alias it uses for an artifact replaced by the id the batch allocated.

    Where an item names what it changes or removes: an artifact the same batch created has no id its
    author could have known.
    """
    resolved = dict(item)
    for field in ("artifact_id", "source_entity", "target_entity"):
        if isinstance(resolved.get(field), str):
            resolved[field] = resolve_ref(resolved[field], ref_map)
    return resolved


def _document_changes(item: dict[str, Any]) -> dict[str, Any]:
    """A document edit's fields: each one the item does not state passed as unchanged."""
    unchanged: dict[str, Any] = dict.fromkeys(
        ("title", "body", "keywords", "extra_frontmatter", "status", "version", "last_updated"),
    )
    return {**unchanged, **_changes(item, "document")}


def _changes(item: dict[str, Any], kind: ArtifactKind) -> dict[str, Any]:
    """The fields *item* asks to change, taken from the catalogue rather than listed again here.

    An absent field is omitted rather than passed as a sentinel, so each write parameter takes its
    own default — which is what distinguishes "not provided" from "set to nothing", and differs per
    parameter. Listing them here meant knowing which sentinel each one used, and the list drifted:
    `edit_connection` accepted `specializations` and `metadata`, and passed neither, so a caller
    setting a connection's specializations was told `wrote: true` and got no change.
    """
    return {field: item[field] for field in CONTENT[kind] if field in item}


def _apply_single_edit(
    *,
    item: dict[str, Any],
    op: str,
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    staged_root: Path,
):
    if op == "edit_entity":
        return artifact_write_ops.edit_entity(
            repo_root=staged_root,
            registry=registry,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=expand_artifact_id(registry, str(item["artifact_id"])),
            dry_run=False,
            **_changes(item, "entity"),
        )
    if op == "delete_entity":
        # Refused while anything still names the entity — a connection, a diagram, a reference.
        return artifact_write_ops.delete_entity(
            repo_root=staged_root,
            registry=registry,
            clear_repo_caches=clear_repo_caches,
            artifact_id=expand_artifact_id(registry, str(item["artifact_id"])),
            dry_run=False,
        )
    if op in {"delete_connection", "delete_document", "delete_diagram"}:
        return apply_single_delete(
            item=item, op=op, root=staged_root, registry=registry, verifier=verifier,
            clear_repo_caches=clear_repo_caches,
        )
    if op == "edit_document":
        return artifact_write_ops.edit_document(
            assert_write_root=assert_engagement_write_root,
            repo_root=staged_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            registry=registry,
            artifact_id=str(item["artifact_id"]),
            dry_run=False,
            **_document_changes(item),
        )
    if op == "edit_diagram":
        return _apply_diagram_edit(
            item=item, registry=registry, verifier=verifier, clear_repo_caches=clear_repo_caches,
            staged_root=staged_root,
        )
    if op == "create_diagram":
        stated: dict[str, Any] = {key: value for key, value in item.items() if key not in {"op", "_ref"}}
        created: dict[str, Any] = {
            "puml": "", "artifact_id": None, "version": "0.1.0", "status": "draft", **stated,
            "group": stated.get("group") or UNCATEGORIZED,
        }
        return artifact_write_ops.create_diagram(
            repo_root=staged_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            dry_run=False,
            last_updated=None,
            **created,
        )
    source_entity = expand_artifact_id(registry, str(item["source_entity"]))
    target_entity = expand_artifact_id(registry, str(item["target_entity"]))
    if item.get("operation", "update") == "remove":
        return artifact_write_ops.remove_connection(
            repo_root=staged_root,
            registry=registry,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            source_entity=source_entity,
            target_entity=target_entity,
            connection_type=item["connection_type"],
            dry_run=False,
        )
    return artifact_write_ops.edit_connection(
        repo_root=staged_root,
        registry=registry,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        source_entity=source_entity,
        target_entity=target_entity,
        connection_type=item["connection_type"],
        dry_run=False,
        **_changes(item, "connection"),
    )


def _apply_diagram_edit(
    *,
    item: dict[str, Any],
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    staged_root: Path,
):
    """A diagram edit drawn as the single tool draws it (`drawn_for_edit`), over the batch's staged model.

    A stated membership, grouping or rendering option without a body regenerates a body the model
    generates; written as stated, the lists changed and the picture did not.
    """
    artifact_id = str(item["artifact_id"])
    changes = _changes(item, "diagram")
    drawn = artifact_write_ops.drawn_for_edit(
        repo_root=staged_root, store=registry.store, verifier=verifier, artifact_id=artifact_id,
        puml=changes.get("puml"), entity_ids=changes.get("entity_ids_used"),
        connection_ids=changes.get("connection_ids_used"), authored_groupings=changes.get("authored_groupings"),
        manual_layout=changes.get("manual_layout"), diagram_entities=changes.get("diagram_entities"),
        rendering_options=changes.get("rendering_options"), edge_labels=changes.get("edge_labels"),
    )
    for field, value in zip(
        ("puml", "entity_ids_used", "connection_ids_used", "authored_groupings", "diagram_entities"),
        (*drawn[:4], drawn.diagram_entities), strict=True,
    ):
        if value is not None:
            changes[field] = value
    if drawn.boxes is not None:
        changes["boxes_handed_over"] = drawn.boxes.handed_over
    return artifact_write_ops.edit_diagram(
        assert_write_root=assert_engagement_write_root,
        repo_root=staged_root,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        dry_run=False,
        **changes,
    )
