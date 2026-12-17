"""Promotion endpoints — plan and execute entity promotion to enterprise repo."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.application.modeling.promotion_provenance import RelationChoice
from src.application.runtime_catalogs import RuntimeCatalogs
from src.infrastructure.rest.contracts.promotion import (
    PromotionPlanResponse,
    PromotionResultResponse,
)
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import TAG_PROMOTION, WRITE_RESPONSES
from src.infrastructure.write.artifact_write.promote_plan_digest import plan_digest
from src.infrastructure.write.artifact_write.promote_plan_row import promotion_plan_row, promotion_result_row

router = APIRouter(tags=[TAG_PROMOTION])

RELATION_OUTCOMES = Field(
    default={},
    description=(
        "What becomes of each directed relation a promoted entity owns whose target stays in the engagement, "
        "by the `connection_id` the plan's `leaving_relations` lists it under: `downgrade` (an association "
        "the engagement entity owns, where the plan offers it) or `leave_behind`. A relation listed with "
        "choices and no stated outcome refuses the plan with a schema error naming it."
    ),
)


class PromotionPlanBody(BaseModel):
    entity_id: str | None = None
    entity_ids: list[str] = []
    exclude_entity_ids: list[str] = []
    document_ids: list[str] = []
    diagram_ids: list[str] = []
    viewpoint_resolutions: dict[str, Literal["promote_alongside", "repin"]] = {}
    relation_outcomes: dict[str, RelationChoice] = RELATION_OUTCOMES


class ConflictResolutionBody(BaseModel):
    engagement_id: str
    strategy: Literal["accept_engagement", "accept_enterprise", "merge"]
    merged_fields: dict[str, Any] | None = None


class PromotionExecuteBody(BaseModel):
    entity_id: str | None = None
    entity_ids: list[str] = []
    exclude_entity_ids: list[str] = []
    document_ids: list[str] = []
    diagram_ids: list[str] = []
    conflict_resolutions: list[ConflictResolutionBody] = []
    group_mapping_resolutions: dict[str, str] = {}
    viewpoint_resolutions: dict[str, Literal["promote_alongside", "repin"]] = {}
    relation_outcomes: dict[str, RelationChoice] = RELATION_OUTCOMES
    plan_digest: str | None = Field(default=None, description=(
        "The `plan_digest` of the plan read. Execution plans again, and is refused (409) where that plan's "
        "digest differs, naming what changed. Without it, or with `accept_current_plan`, nothing is compared; "
        "without either, the answer warns of that."
    ))
    accept_current_plan: bool = Field(default=False, description=(
        "Carry out the plan as it stands at execution, whatever was read."
    ))
    dry_run: bool = True


@router.post("/api/promote/plan", response_model=PromotionPlanResponse)
def promotion_plan(
    body: PromotionPlanBody,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Compute the promotion plan for an explicit selection of artifacts. A promoted entity takes every
    relation it owns along; `connection_ids` in the answer names them, and `leaving_relations` those that cannot go."""
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry
    from src.infrastructure.artifact_index import combined_artifact_index
    from src.infrastructure.write.artifact_write.promote_to_enterprise import plan_promotion

    eng_root, ent_root = s.get_both_roots()
    registry = ArtifactRegistry(combined_artifact_index(eng_root, ent_root))
    repo = s.get_repo()
    try:
        plan = plan_promotion(
            body.entity_id,
            registry,
            repo,
            entity_ids=body.entity_ids or None,
            exclude_entity_ids=set(body.exclude_entity_ids) or None,
            document_ids=body.document_ids or None,
            diagram_ids=body.diagram_ids or None,
            engagement_root=eng_root,
            enterprise_root=ent_root,
            catalogs=catalogs,
            viewpoint_resolutions=body.viewpoint_resolutions or None,
            relation_outcomes=body.relation_outcomes,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {
        "entity_id": body.entity_id or (body.entity_ids[0] if body.entity_ids else ""),
        **promotion_plan_row(plan, (eng_root, ent_root)),
    }


@router.post("/api/promote/execute", response_model=PromotionResultResponse, responses=WRITE_RESPONSES)
def promotion_execute(
    body: PromotionExecuteBody,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Execute a promotion plan built from an explicit selection of artifacts. Execution plans again; with
    `plan_digest` it is refused (409) where that plan is not the one read, naming what changed."""
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry
    from src.infrastructure.artifact_index import combined_artifact_index
    from src.infrastructure.write.artifact_write.promote_execute import execute_promotion
    from src.infrastructure.write.artifact_write.promote_to_enterprise import ConflictResolution, plan_promotion

    eng_root, ent_root = s.get_both_roots()
    registry = ArtifactRegistry(combined_artifact_index(eng_root, ent_root))
    repo = s.get_repo()
    try:
        plan = plan_promotion(
            body.entity_id,
            registry,
            repo,
            entity_ids=body.entity_ids or None,
            exclude_entity_ids=set(body.exclude_entity_ids) or None,
            document_ids=body.document_ids or None,
            diagram_ids=body.diagram_ids or None,
            engagement_root=eng_root,
            enterprise_root=ent_root,
            catalogs=catalogs,
            viewpoint_resolutions=body.viewpoint_resolutions or None,
            relation_outcomes=body.relation_outcomes,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))

    if body.dry_run:
        return {
            "dry_run": True,
            "executed": False,
            "copied_files": [],
            "updated_files": [],
            "created_references": [],
            "replacements": [],
            "verification_errors": [],
            "rolled_back": False,
            "plan_digest": plan_digest(plan),
        }

    from src.infrastructure.git.enterprise_branch_lifecycle import ensure_working_branch
    from src.infrastructure.write.artifact_write.promote_plan_digest import PromotionPlanChanged, hold_to_the_plan_read
    from src.infrastructure.write.artifact_write.promote_transaction import GitWorktreeTransaction

    try:
        uncompared = hold_to_the_plan_read(plan, read=body.plan_digest, accept_current=body.accept_current_plan)
    except PromotionPlanChanged as changed:
        raise HTTPException(409, str(changed)) from changed
    if uncompared is not None:
        plan.warnings.append(uncompared)

    resolutions = [
        ConflictResolution(
            engagement_id=r.engagement_id,
            strategy=r.strategy,
            merged_fields=r.merged_fields,
        )
        for r in body.conflict_resolutions
    ]

    def _branch_and_promote():
        # One write lease for the whole promotion transaction: working branch +
        # copy + state update. Failure resets the branch — never a file loop.
        ensure_working_branch(ent_root)
        return execute_promotion(
            plan,
            eng_root,
            ent_root,
            registry,
            conflict_resolutions=resolutions,
            group_mapping_resolutions=body.group_mapping_resolutions or None,
            viewpoint_resolutions=body.viewpoint_resolutions or None,
            transaction=GitWorktreeTransaction(ent_root),
        )

    # No refresh after it: the execution tells the indexes each file it wrote, on both sides.
    result = s.authorized_write(
            "promotion_execute_promotion", _branch_and_promote)
    return {"dry_run": False, **promotion_result_row(result, (eng_root, ent_root))}
