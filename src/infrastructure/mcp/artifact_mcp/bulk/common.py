"""Shared helpers for bulk MCP write/delete operations."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from src.application.modeling import edit_field_catalogue as catalogue
from src.application.repository_confinement import repository_path
from src.application.verification._issue_serialization import as_verification_result_dict, diagnostic_text
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.provisional_reference import alias_of
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.artifact_mcp.edit_tools import _require_registry, _resolve
from src.infrastructure.mcp.artifact_mcp.write._common import preview
from src.infrastructure.verification.verifier_factory import build_artifact_verifier

from .staged_inventory import CandidateInventoryPort
from .staged_state import staged_registry

KNOWN_DELETE_OPS = frozenset({"delete_entity", "delete_connection", "delete_document", "delete_diagram"})
#: What a change set writes: entities and connections, and the removal of either.
CHANGE_SET_OPS = frozenset({
    "create_entity", "add_connection", "edit_entity", "edit_connection", "delete_entity",
})
#: What the public batch carries in one transaction: the model, the documents written about it and the
#: diagrams that draw it, and the removal of any of them.
KNOWN_OPS = CHANGE_SET_OPS | frozenset({
    "create_document", "edit_document", "create_diagram", "edit_diagram",
    "delete_connection", "delete_document", "delete_diagram",
})

#: The wire envelope: what an item is, and what the caller calls it. Accepted on every op, and
#: deliberately absent from the field catalogue — both are properties of a batch request rather than
#: of an artifact, which is what lets the catalogue be checked against the write functions.
_ENVELOPE = frozenset({"op", "_ref"})

#: The fields each op accepts, so an item carrying anything else is refused rather than performed
#: differently. A field this table does not name is a caller error — a misspelling, or a field
#: borrowed from a sibling tool — and ignoring it silently is how `edit_connection` with `mode:
#: "remove"` (the field is `operation`) ran as an *update* and reported `wrote: true` for a removal
#: that never happened.
#:
#: The edit rows are projections of `edit_field_catalogue`, not a fourth spelling of it. This table
#: was the third, and while the vocabulary was written three times the enterprise entity edit lost
#: `attribute_types` and `specializations` without anything failing.
KNOWN_ITEM_FIELDS: dict[str, frozenset[str]] = {
    "create_entity": _ENVELOPE | catalogue.editable("entity") | frozenset({"artifact_type"}),
    "create_document": frozenset({
        "op", "_ref", "doc_type", "title", "body", "keywords", "artifact_id", "version", "status",
        "group",
        # Model artifacts this document points at, by id or by `$ref:` alias. Rendered as a
        # `References` section of relative links — the reference runs document → model, one way, and
        # is recorded on the document, so no entity is edited to say it is referred to.
        "entity_refs",
    }),
    "add_connection": (
        _ENVELOPE | catalogue.editable("connection") | frozenset({"version", "status"})
    ),
    "edit_entity": _ENVELOPE | catalogue.editable("entity"),
    # `operation` selects update or removal. It is a mode on the request, not a field of the
    # connection, so it stays with the decoder alongside the envelope.
    "edit_connection": _ENVELOPE | catalogue.editable("connection") | frozenset({"operation"}),
    "edit_document": _ENVELOPE | catalogue.editable("document"),
    # A create states the body it draws; generating one from a selection is the single tool's, which
    # reads the committed model to choose it.
    "create_diagram": (
        _ENVELOPE | (catalogue.CONTENT["diagram"] - {"edge_labels", "manual_layout"})
        | frozenset({"artifact_id", "diagram_type", "connection_inference", "auto_include_stereotypes"})
    ),
    "edit_diagram": _ENVELOPE | catalogue.editable("diagram"),
    "delete_entity": _ENVELOPE | catalogue.ADDRESSING["entity"],
    "delete_connection": _ENVELOPE | catalogue.ADDRESSING["connection"],
    "delete_document": _ENVELOPE | catalogue.ADDRESSING["document"],
    "delete_diagram": _ENVELOPE | catalogue.ADDRESSING["diagram"],
}


def unknown_item_fields(item: dict) -> tuple[str, ...]:
    """The fields *item* carries that its op does not accept, in the order they appear."""
    accepted = KNOWN_ITEM_FIELDS.get(str(item.get("op", "")))
    if accepted is None:
        return ()
    return tuple(str(key) for key in item if str(key) not in accepted)


def resolve_ref(value: str, ref_map: dict[str, str]) -> str:
    key = alias_of(value)
    if key is not None:
        resolved = ref_map.get(key)
        if resolved is None:
            raise ValueError(f"Unresolved $ref '{key}' — no create_entity item with _ref='{key}' succeeded")
        return resolved
    return value


def strip_content(result: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in result.items() if key != "content"}


def resolve_root(repo_root: str | None) -> Path:
    root, _registry, _verifier = _resolve(repo_root, need_registry=False)
    return root


def local_apply_paths(repo_root: Path, paths: list[Path]) -> None:
    """Keep the index of *repo_root* current with *paths*, where this process holds one.

    None is built for it. *repo_root* is mostly a batch's stage, and an index of a stage was built here
    on its first write, by scanning the whole repository again, to be kept current for readers that ask
    the stage's own store instead (`this_repository_as_staged`). An index built later reads the files as
    they are then."""
    from src.infrastructure.artifact_index import held_artifact_index

    if (index := held_artifact_index(repo_root)) is not None:
        index.apply_file_changes(paths)


def temp_repo_callbacks(
    repo_root: Path,
) -> tuple[Callable[[Path], None], set[Path]]:
    changed_paths: set[Path] = set()

    def clear_repo_caches(path: Path) -> None:
        changed_paths.add(path.resolve())
        local_apply_paths(repo_root, [path])

    return clear_repo_caches, changed_paths


def normalize_staged_result(
    result: dict[str, object],
    *,
    staged_root: Path,
    live_root: Path,
    dry_run: bool,
    committed: bool,
) -> dict[str, object]:
    out = dict(result)
    if isinstance(error := out.get("error"), str):
        out["error"] = diagnostic_text(error, (staged_root, live_root))
    if dry_run or not committed:
        out["wrote"] = False
    # The file the item wrote, as the staged batch leaves it, shown on a dry run against the live file
    # it would replace: the change to a file that exists, the whole of one that does not.
    if dry_run and isinstance(label := out.get("path"), str) and (staged := staged_root / label).is_file():
        live = live_root / label
        out.update(preview(
            staged.read_text(encoding="utf-8"), live.read_text(encoding="utf-8") if live.is_file() else None,
            label=label,
        ))
    out.pop("dry_run", None)
    # Strip per-item verification when passing — batch-level verification covers this
    verification = out.get("verification")
    if isinstance(verification, dict) and verification.get("valid") and not verification.get("issues"):
        del out["verification"]
    return out


def unexecuted_batch_verification() -> dict[str, object]:
    """What a batch that was stopped before verification answers in its place.

    Not valid, because nothing established that it is; not executed, so a caller can tell "refused by
    verification" from "never reached it" without reading the items.
    """
    return {
        "valid": False,
        "executed": False,
        "repo_root": ".",
        "counts": {"files": 0, "valid_files": 0, "invalid_files": 0, "errors": 0, "warnings": 0, "advice": 0},
        "results": [],
    }


def _verification_payload(
    *,
    roots: tuple[Path, ...],
    registry: ArtifactRegistry,
    results: list[VerificationResult],
    executed: bool,
    preexisting_invalid_paths: set[Path] | None = None,
) -> dict[str, object]:
    invalid = [result for result in results if not result.valid]
    # Every file with something to say, not only the ones that fail: `counts.warnings` counts the
    # warnings on valid files too, and a count whose findings are nowhere in the answer cannot be
    # acted on.
    reported = [result for result in results if result.issues or not result.valid]
    # When preexisting_invalid_paths is provided, neighbour files whose invalidity
    # predates this batch are non-blocking.  Only files that are newly invalid
    # (i.e. not already broken in the live repo) block the commit.
    if preexisting_invalid_paths is not None:
        blocking_invalid = [result for result in invalid if result.path.resolve() not in preexisting_invalid_paths]
    else:
        blocking_invalid = invalid
    return {
        "valid": not blocking_invalid,
        "executed": executed,
        "counts": {
            "files": len(results),
            "valid_files": sum(1 for result in results if result.valid),
            "invalid_files": len(invalid),
            "errors": sum(len(result.errors) for result in results),
            "warnings": sum(len(result.warnings) for result in results),
            # Never blocking: a batch is refused for an invalid file, and advice never makes one.
            "advice": sum(len(result.advice) for result in results),
        },
        "results": [as_verification_result_dict(result, roots=roots) for result in reported],
        "repo_root": repository_path(roots[0], roots),
        "registry_entities": len(registry.entity_ids()),
    }


_PUML_SYNTAX_CODES: frozenset[str] = frozenset({"E350", "W350", "W351", "W352"})


def _preexisting_invalid_paths(
    *,
    invalid_neighbor_staged_results: list,
    staged_root: Path,
    live_root: Path,
) -> set[Path]:
    """Return the subset of invalid neighbour staged paths whose invalidity
    predates this batch (i.e. they were already invalid in the live repo).

    Performance contract: no PlantUML subprocess is spawned.

    Strategy per neighbour file:
    1. Map staged path → live path.  If live path does not exist the file is
       new (batch created it) → not pre-existing.
    2. Re-verify the live file without the PlantUML syntax check (pure
       structural/reference rules, all in-process).
       - If the live result is invalid → pre-existing regardless of cause.
       - If the live result is valid, inspect the *staged* issues:
         · If every staged issue has a PlantUML syntax code (E350/W350/W351/
           W352) the file body was already broken before the batch — the batch
           never rewrites neighbour diagram bodies — so it is pre-existing.
         · Otherwise at least one staged issue is a reference/structural error
           that didn't exist in the live repo, meaning the batch caused it →
           not pre-existing → blocking.
    """
    if not invalid_neighbor_staged_results:
        return set()

    from src.application.verification._verifier_inventory import inventory_files

    live_registry = ArtifactRegistry(shared_artifact_index([live_root]))
    # check_puml_syntax=False: avoid spawning any subprocess in this path.

    live_verifier = build_artifact_verifier(
        live_registry, check_puml_syntax=False, catalogs=process_runtime_catalogs()
    )
    # Build the live inventory once to get authoritative file-type mappings.
    live_inv = inventory_files(live_root, include_diagrams=True)

    staged_root_resolved = staged_root.resolve()
    preexisting: set[Path] = set()

    for staged_result in invalid_neighbor_staged_results:
        staged_path = staged_result.path
        try:
            rel = staged_path.resolve().relative_to(staged_root_resolved)
        except ValueError:
            continue
        live_path = (live_root / rel).resolve()
        if not live_path.exists():
            # File is new — created by this batch.  Never pre-existing.
            continue
        rel_str = str(rel)
        file_type = live_inv.file_type_by_relpath.get(rel_str)
        if file_type is None:
            # Not tracked (e.g. a docs/ file); cannot determine — skip.
            continue
        live_result = live_verifier.verify_as(file_type, live_path)

        if not live_result.valid:
            # Already broken in live repo → pre-existing.
            preexisting.add(staged_path.resolve())
        elif all(issue.code in _PUML_SYNTAX_CODES for issue in staged_result.issues):
            # Live structural/reference checks pass, but the staged result has
            # only PlantUML syntax issues.  The batch never rewrites diagram
            # bodies, so those syntax errors were already in the file →
            # pre-existing.
            preexisting.add(staged_path.resolve())
        # else: live is valid but staged has non-syntax errors → batch caused
        # them → blocking (do not add to preexisting).

    return preexisting


def stage_batch_verification(
    repo_root: Path,
    *,
    changed_paths: set[Path],
    directly_changed_paths: set[Path] | None = None,
    live_root: Path | None = None,
) -> dict[str, object]:

    registry = (
        staged_registry(live_root=live_root, staged_root=repo_root, touched_paths=changed_paths)
        if live_root is not None
        else ArtifactRegistry(shared_artifact_index([repo_root]))
    )
    inventory = (
        CandidateInventoryPort(registry=registry, changed_paths=changed_paths)
        if live_root is not None
        else None
    )
    verifier = build_artifact_verifier(
        registry,
        catalogs=process_runtime_catalogs(),
        file_inventory=inventory,
    )
    results = verifier.verify_paths(
        repo_root,
        changed_paths=sorted(changed_paths),
        verification_scope="impacted",
        include_diagrams=True,
    )

    preexisting: set[Path] | None = None
    if directly_changed_paths is not None and live_root is not None:
        # Identify invalid neighbour files — those not directly written by this
        # batch.  For each, check whether they were already invalid before the
        # batch by re-verifying against the live repo.
        directly_changed_resolved = {p.resolve() for p in directly_changed_paths}
        invalid_neighbor_results = [
            result for result in results if not result.valid and result.path.resolve() not in directly_changed_resolved
        ]
        preexisting = _preexisting_invalid_paths(
            invalid_neighbor_staged_results=invalid_neighbor_results,
            staged_root=repo_root,
            live_root=live_root,
        )

    return _verification_payload(
        roots=(repo_root,) if live_root is None else (repo_root, live_root),
        registry=registry,
        results=results,
        executed=True,
        preexisting_invalid_paths=preexisting,
    )


def batch_verification(
    repo_root: str | None,
    *,
    dry_run: bool,
    executed: bool,
    changed_paths: list[Path] | None = None,
    verification_scope: Literal["changed", "impacted", "full"] = "full",
) -> dict[str, object]:
    if dry_run or not executed:
        return {
            "valid": True,
            "executed": False,
            "counts": {"files": 0, "valid_files": 0, "invalid_files": 0, "errors": 0, "warnings": 0, "advice": 0},
            "results": [],
        }

    root, registry, verifier = _resolve(repo_root, need_registry=True)
    registry = _require_registry(registry)
    if changed_paths and verification_scope in {"changed", "impacted"}:
        results = verifier.verify_paths(
            root,
            changed_paths=changed_paths,
            verification_scope=verification_scope,
            include_diagrams=True,
        )
    else:
        results = verifier.verify_all(root, include_diagrams=True)
    return _verification_payload(
        roots=(root,),
        registry=registry,
        results=results,
        executed=True,
    )
