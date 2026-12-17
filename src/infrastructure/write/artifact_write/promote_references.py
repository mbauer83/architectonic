"""The engagement's side of a promotion: each promoted artifact is replaced by a reference to its enterprise
copy.

Run strictly after the enterprise's side is verified and committed (`promote_execute`). The reference records
what it replaced — where the artifact lay, on which commit, and the original of each relation that could not
go along — and the engagement entities at the other end of those relations gain what stands for them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.artifacts.query import ArtifactRepository
from src.application.modeling.promotion_provenance import PromotionProvenance
from src.application.repository_confinement import is_within
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.clock import utc_now_iso_millis
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.git.git_repository_state import current_commit
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.write.artifact_write._promote_file_ops import (
    update_body_references,
    update_outgoing_references,
)
from src.infrastructure.write.artifact_write.global_artifact_reference import ensure_global_artifact_reference
from src.infrastructure.write.artifact_write.parse_existing import parse_entity_file
from src.infrastructure.write.artifact_write.promote_leaving_relations import LeavingRelation, write_stand_ins
from src.infrastructure.write.artifact_write.promote_replacements import ReferenceReplacement, engagement_files
from src.infrastructure.write.artifact_write.promote_to_enterprise import (
    ConflictResolution,
    PromotionPlan,
    PromotionResult,
)
from src.infrastructure.write.artifact_write.repository_files import remove_file


def _accepted_engagement_ids(confs: list[Any], resolutions: dict[str, ConflictResolution]) -> list[str]:
    return [
        c.engagement_id
        for c in confs
        if (r := resolutions.get(c.engagement_id)) is not None and r.strategy == "accept_engagement"
    ]


@dataclass(frozen=True, slots=True)
class _Owed:
    """One engagement artifact a promotion replaces with a reference, and what the reference stands for."""

    artifact_id: str
    kind: str
    stands_for: str
    name: str | None = None
    leaving: tuple[LeavingRelation, ...] = ()


def _owed(plan: PromotionPlan, eng_repo: ArtifactRepository, resolutions: dict[str, ConflictResolution]) -> list[_Owed]:
    """Every artifact `plan` replaces with a reference, in the order it replaces them: what it promoted now,
    then the originals an earlier promotion of the same artifacts left (`originals_to_replace`)."""
    def leaving(eid: str) -> tuple[LeavingRelation, ...]:
        return tuple(one for one in plan.leaving_relations if one.source_id == eid)

    # An entity the enterprise already held is referred to by the enterprise's id for it: that is the artifact
    # the reference stands for, whichever version of it was kept.
    entities = {eid: eid for eid in plan.entities_to_add} | {c.engagement_id: c.enterprise_id for c in plan.conflicts}
    documents = plan.documents_to_add + _accepted_engagement_ids(plan.doc_conflicts, resolutions)
    diagrams = plan.diagrams_to_add + _accepted_engagement_ids(plan.diagram_conflicts, resolutions)
    return [
        *(_Owed(eid, "entity", target, leaving=leaving(eid)) for eid, target in entities.items()),
        *(_Owed(did, "document", did, name=doc.title if (doc := eng_repo.get_document(did)) else did)
          for did in documents),
        *(_Owed(did, "diagram", did, name=diag.name if (diag := eng_repo.get_diagram(did)) else did)
          for did in diagrams),
        *(owed for aid in plan.originals_to_replace if (owed := _held_original(aid, eng_repo, leaving)) is not None),
    ]


def _held_original(
    aid: str, eng_repo: ArtifactRepository, leaving: Callable[[str], tuple[LeavingRelation, ...]],
) -> _Owed | None:
    """The original the engagement still holds of an artifact the enterprise holds under its id."""
    if eng_repo.get_entity(aid) is not None:
        return _Owed(aid, "entity", aid, leaving=leaving(aid))
    if (doc := eng_repo.get_document(aid)) is not None:
        return _Owed(aid, "document", aid, name=doc.title)
    if (diag := eng_repo.get_diagram(aid)) is not None:
        return _Owed(aid, "diagram", aid, name=diag.name)
    return None


def replace_promoted_with_references(
    plan: PromotionPlan,
    engagement_root: Path,
    eng_repo: ArtifactRepository,
    registry: ArtifactRegistry,
    result: PromotionResult,
    resolutions: dict[str, ConflictResolution],
    changed: Callable[[Path], None],
) -> None:
    """Replace every artifact `plan` promoted with a reference to the enterprise's, and answer each by outcome
    (`result.replacements`): one that fails is named and stays an original, and the others are still
    replaced. Run again — a promotion of the same selection — it completes what is left. Each engagement
    file written or removed is told to *changed*."""
    promoted_on, promoted_at = current_commit(engagement_root) or "", utc_now_iso_millis()
    held_here = engagement_files(engagement_root)
    for owed in _owed(plan, eng_repo, resolutions):
        try:
            reference = _replace_artifact_with_gar(
                owed.artifact_id, engagement_root, eng_repo, registry, held_here, result, owed.kind,
                name=owed.name, promoted_on=promoted_on, promoted_at=promoted_at, leaving=owed.leaving,
                stands_for=owed.stands_for, changed=changed,
            )
        except Exception as exc:  # noqa: BLE001 — each artifact's failure is answered, and the rest still replaced
            reason = str(exc) or type(exc).__name__
            left = ReferenceReplacement(owed.artifact_id, owed.kind, "still_original", reason=reason)
            result.replacements.append(left)
            continue
        if reference is not None:
            result.replacements.append(ReferenceReplacement(owed.artifact_id, owed.kind, "replaced", reference))


def _infer_gar_name_subtype(src: Path, aid: str, artifact_type: str, name: str | None) -> tuple[str, str | None]:
    """Resolve the GAR display name and (for entities) the underlying entity subtype from the source file."""
    if name is not None and artifact_type != "entity":
        return name, None
    try:
        fm = parse_entity_file(src).frontmatter
        resolved_name = name if name is not None else str(fm.get("name", aid))
        subtype = (str(fm.get("artifact-type", "")) or None) if artifact_type == "entity" else None
        return resolved_name, subtype
    except Exception:  # noqa: BLE001
        return (name if name is not None else aid), None


def _remove_promoted_file(path: Path, eng_root: Path, result: Any, changed: Callable[[Path], None]) -> None:
    """Unlink a promoted source file, recording the removal. A file already gone is not a failure; one that
    cannot be removed is, and leaves the original held (`replace_promoted_with_references` answers it)."""
    if not path.exists():
        return
    remove_file(path)
    changed(path)
    result.updated_files.append(f"[removed] {path.relative_to(eng_root)}")


def _replace_artifact_with_gar(
    aid: str,
    eng_root: Path,
    eng_repo: Any,
    registry: Any,
    held_here: ArtifactRegistry,
    result: Any,
    artifact_type: str,
    *,
    name: str | None = None,
    promoted_on: str = "",
    promoted_at: str = "",
    leaving: Sequence[LeavingRelation] = (),
    stands_for: str | None = None,
    changed: Callable[[Path], None],
) -> str | None:
    """Replace a promoted engagement artifact with a GAR proxy that records what it replaced: where the
    artifact lay, and the original of each relation that could not go along. The engagement entities at the
    other end of those relations gain what stands for them. `stands_for` is the enterprise's id for the
    artifact where that is not the engagement's. Answers the reference, or None where the engagement holds
    no original (`held_here`: where an id is held on both sides, the engagement's file)."""
    src = held_here.find_file_by_id(aid)
    if src is None or not is_within(src, eng_root):
        return None
    name, entity_subtype = _infer_gar_name_subtype(src, aid, artifact_type, name)

    gar_result = ensure_global_artifact_reference(
        engagement_repo=eng_repo,
        engagement_root=eng_root,
        verifier=build_artifact_verifier(None, catalogs=process_runtime_catalogs()),
        clear_repo_caches=changed,
        global_artifact_id=stands_for or aid,
        global_artifact_name=name,
        global_artifact_type=artifact_type,
        global_artifact_entity_type=entity_subtype,
        provenance=PromotionProvenance(
            path=src.relative_to(eng_root).as_posix(), commit=promoted_on,
            relations=tuple(one.original() for one in leaving), promoted_at=promoted_at,
        ),
        dry_run=False,
    )
    if leaving and "GAR already exists" in gar_result.warnings:
        # The engagement referred to the enterprise artifact before, and that reference is not this
        # promotion's to rewrite: the originals have nowhere to be recorded, so each is named.
        result.plan.warnings.extend(
            f"The original of the relation {one.connection_id} ({one.outcome}) is not recorded: the reference "
            f"{gar_result.artifact_id} was held before this promotion." for one in leaving
        )
    result.updated_files.append(f"[created GAR] {gar_result.artifact_id}")
    result.created_references.append(gar_result.artifact_id)

    if artifact_type == "entity":
        for rewritten in update_outgoing_references(aid, gar_result.artifact_id, eng_root, result):
            changed(rewritten)
        for written in write_stand_ins(
            leaving, gar_result.artifact_id, file_of=registry.find_file_by_id, changed=changed,
        ):
            result.updated_files.append(f"[relation kept with the engagement entity] {written}")
    else:
        update_body_references(aid, eng_root, result)

    _remove_promoted_file(src, eng_root, result, changed)
    if artifact_type == "entity":
        _remove_promoted_file(src.with_suffix(".outgoing.md"), eng_root, result, changed)
    return gar_result.artifact_id
