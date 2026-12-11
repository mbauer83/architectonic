"""Creating the documents of a staged bulk write, with the model references each one records."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.repository.groups import UNCATEGORIZED
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp.write._common import _out
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.write import artifact_write_ops

from .common import resolve_ref, strip_content
from .refused_items import RefusedItems, awaiting_result, verification_refusal
from .write_apply import error_result


def apply_create_documents(
    creates_doc: list[tuple[int, dict[str, Any]]],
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
    """Documents, created after the entities so a reference can point at one of them.

    `entity_refs` is what makes a document a *commentary* on the model: each entry — an id, or the
    `$ref:` alias of an entity this same batch created — is resolved to the file it names and
    rendered as a relative markdown link in a `References` section. The reference runs document →
    model and is recorded on the document, so no entity is edited to say it is referred to.
    """
    for index, item in creates_doc:
        ref = item.get("_ref")
        if (awaited := refused.awaited_by(item)) is not None:
            results[index] = awaiting_result("create_document", awaited, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)
            continue
        try:
            references = _reference_paths(item.get("entity_refs"), ref_map, current_registry)
            result = artifact_write_ops.create_document(
                repo_root=staged_root,
                verifier=build_artifact_verifier(None, catalogs=process_runtime_catalogs()),
                clear_repo_caches=clear_repo_caches,
                doc_type=item["doc_type"],
                title=item["title"],
                body=item.get("body"),
                keywords=item.get("keywords"),
                extra_frontmatter=None,
                artifact_id=item.get("artifact_id"),
                version=item.get("version", "0.1.0"),
                status=item.get("status", "draft"),
                last_updated=None,
                dry_run=False,
                group=item.get("group") or UNCATEGORIZED,
                references=references,
            )
            out = strip_content(_out(result, roots=(staged_root,), dry_run=False))
            out["op"] = "create_document"
            results[index] = out
            if not result.wrote:
                out["error"] = verification_refusal(out)
                refused.refuse(index, item)
            elif ref:
                ref_map[ref] = str(out["artifact_id"])
        except Exception as exc:  # noqa: BLE001
            results[index] = error_result("create_document", exc, dry_run=dry_run, operation_id=operation_id)
            refused.refuse(index, item)


def _reference_paths(
    raw: object, ref_map: dict[str, str], current_registry: Callable[[], ArtifactRegistry]
) -> list[Path]:
    """The files the given ids name. An id that resolves to nothing is dropped rather than fatal —
    a reference to something absent is a dangling link, which the verifier already reports, and it
    must not take the whole batch down with it."""
    if not isinstance(raw, list) or not raw:
        return []
    registry = current_registry()
    paths: list[Path] = []
    for value in raw:
        artifact_id = resolve_ref(str(value), ref_map)
        record = registry.get_entity(artifact_id)
        if record is not None:
            paths.append(Path(record.path))
    return paths
