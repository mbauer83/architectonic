"""Execute a promotion plan — copy artifact files to enterprise repo."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.repository.artifact_location import artifact_kind_at
from src.infrastructure.artifact_index import notify_paths_changed, shared_artifact_index
from src.infrastructure.write.artifact_write._promote_conflicts import (
    build_handler,
    carry_owned_relations,
    resolve_simple_conflict,
)
from src.infrastructure.write.artifact_write._promote_file_ops import (
    TargetResolver,
    copy_entity,
    copy_simple,
    make_target_resolver,
)
from src.infrastructure.write.artifact_write._promote_icons import name_the_enterprise_icons
from src.infrastructure.write.artifact_write._promote_viewpoints import ViewpointResolution, apply_viewpoint_resolutions
from src.infrastructure.write.artifact_write.promote_leaving_relations import refusing_what_was_not_decided
from src.infrastructure.write.artifact_write.promote_references import replace_promoted_with_references
from src.infrastructure.write.artifact_write.promote_replacements import unfinished
from src.infrastructure.write.artifact_write.promote_to_enterprise import (
    ConflictResolution,
    PromotionPlan,
    PromotionResult,
)
from src.infrastructure.write.artifact_write.promote_transaction import (
    FileBackupTransaction,
    PromotionTransaction,
)
from src.infrastructure.write.artifact_write.verify import collect_verification_errors


@dataclass
class _ExecCtx:
    """Shared state threaded through the phases of a single promotion execution."""

    plan: PromotionPlan
    engagement_root: Path
    enterprise_root: Path
    registry: ArtifactRegistry
    result: PromotionResult
    eng_repo: ArtifactRepository
    resolve_target: TargetResolver
    resolutions: dict[str, ConflictResolution]
    slug_remap: dict[str, str]
    ent_copied: list[Path] = field(default_factory=list)
    ent_backups: list[tuple[Path, bytes | None]] = field(default_factory=list)


def _copy_entities(ctx: _ExecCtx) -> None:
    for eid in ctx.plan.entities_to_add:
        copy_entity(
            eid, ctx.engagement_root, ctx.enterprise_root, ctx.registry, ctx.result,
            ctx.ent_copied, ctx.ent_backups, ctx.resolve_target,
            refusing_what_was_not_decided(eid, ctx.plan.leaving_relations),
            group_slug_remap=ctx.slug_remap or None,
        )


def _apply_entity_conflicts(ctx: _ExecCtx) -> None:
    """Keep the version of each conflicting entity its resolution names, then give the enterprise entity the
    relations the engagement's owned: the engagement's entity becomes a reference whichever version is kept."""
    for conflict in ctx.plan.conflicts:
        res = ctx.resolutions.get(conflict.engagement_id)
        handler = build_handler(res) if res is not None else None
        if res is None:
            ctx.result.plan.warnings.append(
                f"No resolution for conflict {conflict.engagement_id} — the enterprise version is kept"
            )
        elif handler is None:
            ctx.result.plan.warnings.append(
                f"Unrecognised resolution strategy {res.strategy!r} for {conflict.engagement_id} — "
                "the enterprise version is kept"
            )
        else:
            handler.handle(conflict, ctx.enterprise_root, ctx.registry, ctx.result, ctx.ent_backups)
        carry_owned_relations(
            conflict, ctx.enterprise_root, ctx.registry, ctx.result, ctx.ent_backups,
            resolve_target=ctx.resolve_target,
            on_leaving=refusing_what_was_not_decided(conflict.engagement_id, ctx.plan.leaving_relations),
            engagement_wins=handler is not None and handler.engagement_wins,
        )


def _copy_simple_artifacts(ctx: _ExecCtx) -> None:
    def _copy(did: str) -> None:
        copy_simple(
            did, ctx.engagement_root, ctx.enterprise_root, ctx.registry,
            ctx.result, ctx.ent_copied, ctx.ent_backups, ctx.slug_remap,
        )

    def _resolve(dc: Any, kind: str) -> None:
        resolve_simple_conflict(
            dc, kind, ctx.engagement_root, ctx.enterprise_root, ctx.registry,
            ctx.result, ctx.ent_backups, ctx.resolutions,
        )

    for did in ctx.plan.documents_to_add:
        _copy(did)
    for dc in ctx.plan.doc_conflicts:
        _resolve(dc, "document")
    copied_before = len(ctx.ent_copied)
    for did in ctx.plan.diagrams_to_add:
        _copy(did)
    for iid in ctx.plan.icons_to_add:
        _copy(iid)  # the engagement keeps its copy: other diagrams there may show it
    for diag_dc in ctx.plan.diagram_conflicts:
        _resolve(diag_dc, "diagram")
    for path in _promoted_diagrams(ctx, ctx.ent_copied[copied_before:]):
        name_the_enterprise_icons(path, ctx.plan.icons_held_by_picture)


def _promoted_diagrams(ctx: _ExecCtx, copied: list[Path]) -> list[Path]:
    """The enterprise files the promoted diagrams now occupy: new copies, and accepted engagement versions."""
    added = [p for p in copied if artifact_kind_at(p.relative_to(ctx.enterprise_root)) == "diagram"]
    accepted = [
        path for dc in ctx.plan.diagram_conflicts
        if (r := ctx.resolutions.get(dc.engagement_id)) is not None and r.strategy == "accept_engagement"
        and (path := ctx.registry.find_file_by_id(dc.enterprise_id)) is not None
    ]
    return [*added, *accepted]


def _written(transaction: PromotionTransaction) -> list[Path]:
    """Every enterprise file the act's journal names — copied in, or changed with its bytes held — for the
    indexes to be told of, file by file: told of the enterprise's root instead, each rescanned it whole."""
    return [*transaction.copied, *(path for path, _before in transaction.backups)]


def execute_promotion(
    plan: PromotionPlan,
    engagement_root: Path,
    enterprise_root: Path,
    registry: ArtifactRegistry,
    *,
    conflict_resolutions: list[ConflictResolution] | None = None,
    group_mapping_resolutions: dict[str, str] | None = None,
    viewpoint_resolutions: Mapping[str, ViewpointResolution] | None = None,
    transaction: PromotionTransaction | None = None,
) -> PromotionResult:
    """Execute a plan: enterprise writes inside *transaction*, then engagement cleanup.

    The transaction brackets every enterprise-side write and journals each one; callers that promote on
    the enterprise working branch pass a ``GitWorktreeTransaction``, whose abort also protects the work
    left unsaved before the act. An abort undoes the journal and nothing else, and what it could not put
    back is said among the plan's warnings. Engagement-side GAR replacement runs strictly AFTER the
    transaction commits: a failure there must never take the (verified) enterprise
    state down with it — that would unlink engagement originals while rolling back
    the enterprise copies, losing the artifact on both sides.
    """
    result = PromotionResult(plan=plan, executed=False)
    if plan.schema_errors:
        result.verification_errors = list(plan.schema_errors)
        return result

    from src.infrastructure.write.artifact_write.global_artifact_reference import build_gar_map  # noqa: PLC0415

    eng_repo = ArtifactRepository(shared_artifact_index(engagement_root), scope=UNRESTRICTED)
    held_as = {c.engagement_id: c.enterprise_id for c in plan.conflicts}
    slug_remap = group_mapping_resolutions or {}
    tx = transaction if transaction is not None else FileBackupTransaction()
    ctx = _ExecCtx(
        plan=plan,
        engagement_root=engagement_root,
        enterprise_root=enterprise_root,
        registry=registry,
        result=result,
        eng_repo=eng_repo,
        resolve_target=make_target_resolver(
            build_gar_map(eng_repo), set(plan.entities_to_add), registry.enterprise_entity_ids(), held_as,
        ),
        resolutions={r.engagement_id: r for r in (conflict_resolutions or [])},
        slug_remap=slug_remap,
        ent_copied=tx.copied,
        ent_backups=tx.backups,
    )

    try:
        tx.begin()
    except Exception as exc:  # noqa: BLE001
        result.verification_errors.append(f"Could not begin the promotion transaction — nothing written: {exc}")
        return result

    try:
        _copy_entities(ctx)
        _apply_entity_conflicts(ctx)
        _copy_simple_artifacts(ctx)
        apply_viewpoint_resolutions(
            plan.viewpoint_dependencies,
            viewpoint_resolutions,
            engagement_root=engagement_root,
            enterprise_root=enterprise_root,
            registry=registry,
            backups=ctx.ent_backups,
        )
        notify_paths_changed(_written(tx))

        result.verification_errors = collect_verification_errors(enterprise_root, include_diagrams=True)
        if result.verification_errors:
            result.plan.warnings.extend(tx.abort())
            notify_paths_changed(_written(tx))
            result.rolled_back = True
            return result

        if plan.group_mapping:
            from src.infrastructure.write.artifact_write._promote_groups import (  # noqa: PLC0415
                update_enterprise_groups,
            )

            update_enterprise_groups(enterprise_root, engagement_root, plan.group_mapping, slug_remap, tx.backups)

        tx.commit()
        result.executed = True
    except Exception as exc:  # noqa: BLE001
        result.plan.warnings.extend(tx.abort())
        notify_paths_changed(_written(tx))
        result.rolled_back = True
        result.executed = False
        result.verification_errors.append(str(exc))
        return result

    changed: list[Path] = []
    try:
        replace_promoted_with_references(
            plan, engagement_root, eng_repo, registry, result, ctx.resolutions, changed=changed.append,
        )
    except Exception as exc:  # noqa: BLE001
        result.plan.warnings.append(
            f"Promotion succeeded, but replacing the promoted engagement artifacts with references stopped: {exc}. "
            "The enterprise repository is intact and was NOT rolled back. Promote the same selection again to "
            "complete it: each original still held is replaced by a reference."
        )
    notify_paths_changed(changed)
    if (left := unfinished(result.replacements)) is not None:
        result.plan.warnings.append(left)
    return result
