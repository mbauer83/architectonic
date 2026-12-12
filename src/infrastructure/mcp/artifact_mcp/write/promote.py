"""MCP write tools: promotion to enterprise."""

from typing import TYPE_CHECKING

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

if TYPE_CHECKING:
    from src.infrastructure.write.artifact_write._promote_viewpoints import ViewpointResolution

from src.infrastructure.mcp.artifact_mcp.write._common import (
    clear_caches_for_repo,
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
)
from src.infrastructure.mcp.tool_annotations import DESTRUCTIVE_LOCAL_WRITE


def artifact_promote_to_enterprise(
    *,
    entity_id: str,
    entity_ids: list[str] | None = None,
    document_ids: list[str] | None = None,
    diagram_ids: list[str] | None = None,
    dry_run: bool = True,
    conflict_resolutions: list[dict[str, object]] | None = None,
    exclude_entities: list[str] | None = None,
    viewpoint_resolutions: dict[str, str] | None = None,
    group_mapping_resolutions: dict[str, str] | None = None,
    relation_outcomes: dict[str, str] | None = None,
    plan_digest: str | None = None,
    accept_current_plan: bool = False,
    repo_root: str | None = None,
    enterprise_root: str | None = None,
) -> dict[str, object]:
    """Promote entities, documents, and diagrams from engagement to enterprise repo.

    Defaults use repos from arch-init workspace config (repo_root, enterprise_root optional).
    Promotion is explicit: only the selected artifacts are promoted.
    After promotion, promoted engagement artifacts are replaced by GAR proxies.
    dry_run=true returns the plan without modifying any files.
    viewpoint_resolutions maps a viewpoint slug to 'promote_alongside' or 'repin'.
    relation_outcomes maps a connection_id from the plan's leaving_relations to 'downgrade' or 'leave_behind'.
    plan_digest is the digest of the plan read; executing over a plan that changed since is refused.
    """
    from typing import cast

    from src.application.modeling.promotion_provenance import relation_choice
    from src.infrastructure.app_bootstrap import process_runtime_catalogs
    from src.infrastructure.mcp.artifact_mcp.context import resolve_enterprise_repo_root
    from src.infrastructure.write.artifact_write.promote_execute import execute_promotion
    from src.infrastructure.write.artifact_write.promote_plan_row import promotion_plan_row, promotion_result_row
    from src.infrastructure.write.artifact_write.promote_to_enterprise import ConflictResolution, plan_promotion

    valid_viewpoint_resolutions = ("promote_alongside", "repin")
    invalid = sorted(
        f"{slug!r}: {value!r}"
        for slug, value in (viewpoint_resolutions or {}).items()
        if value not in valid_viewpoint_resolutions
    )
    if invalid:
        raise ValueError(
            f"Invalid viewpoint_resolutions ({', '.join(invalid)}); each value must be one of "
            f"{valid_viewpoint_resolutions}"
        )
    vp_resolutions = cast("dict[str, ViewpointResolution] | None", viewpoint_resolutions)
    unreadable = sorted(
        f"{key!r}: {value!r}" for key, value in (relation_outcomes or {}).items() if relation_choice(value) is None
    )
    if unreadable:
        raise ValueError(
            f"Invalid relation_outcomes ({', '.join(unreadable)}); each value must be 'downgrade' or 'leave_behind'"
        )

    eng_root = resolve_repo_roots(
        repo_scope="engagement",
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=None,
    )[0]
    ent_root = resolve_enterprise_repo_root(enterprise_root=enterprise_root)
    both_roots = resolve_repo_roots(
        repo_scope="both",
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=enterprise_root,
    )
    both_key = roots_key(both_roots)
    registry = registry_cached(both_key)
    repo = repo_cached(both_key)

    plan = plan_promotion(
        entity_id,
        registry,
        repo,
        entity_ids=entity_ids or [entity_id],
        exclude_entity_ids=set(exclude_entities) if exclude_entities else None,
        document_ids=document_ids or None,
        diagram_ids=diagram_ids or None,
        engagement_root=eng_root,
        enterprise_root=ent_root,
        catalogs=process_runtime_catalogs(),
        viewpoint_resolutions=vp_resolutions,
        relation_outcomes=relation_outcomes,
    )

    out: dict[str, object] = {
        "dry_run": dry_run,
        "entity_id": entity_id,
        **promotion_plan_row(plan, (eng_root, ent_root)),
    }

    if not dry_run:
        from src.infrastructure.git.enterprise_branch_lifecycle import ensure_working_branch
        from src.infrastructure.write.artifact_write.promote_plan_digest import hold_to_the_plan_read
        from src.infrastructure.write.artifact_write.promote_transaction import GitWorktreeTransaction

        if (uncompared := hold_to_the_plan_read(plan, read=plan_digest, accept_current=accept_current_plan)):
            plan.warnings.append(uncompared)
        ensure_working_branch(ent_root)

        resolutions = [
            ConflictResolution(
                engagement_id=str(r["engagement_id"]),
                strategy=r["strategy"],  # type: ignore[arg-type]
                merged_fields=r.get("merged_fields"),  # type: ignore[arg-type]
            )
            for r in (conflict_resolutions or [])
        ]
        result = execute_promotion(
            plan,
            eng_root,
            ent_root,
            registry,
            conflict_resolutions=resolutions,
            group_mapping_resolutions=group_mapping_resolutions or None,
            viewpoint_resolutions=vp_resolutions,
            transaction=GitWorktreeTransaction(ent_root),
        )
        out.update(promotion_result_row(result, (eng_root, ent_root)))
        if result.executed:
            clear_caches_for_repo(eng_root)

    return out


def register(mcp: MCPServer) -> None:
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool  # noqa: PLC0415

    register_mutation_tool(
        mcp,
        artifact_promote_to_enterprise,
        name="artifact_promote_to_enterprise",
        title="Artifact Write: Promote to Enterprise",
        description=(
            "Promote an explicit selection of entities, documents, and diagrams "
            "from the engagement repo to the enterprise repo (entity_ids, "
            "document_ids, diagram_ids; entity_id names the selection root). A promoted entity takes "
            "every relation it owns along: the plan's connection_ids names those that go, and "
            "leaving_relations those that cannot. Defaults use "
            "arch-init workspace config. After successful promotion each promoted engagement "
            "artifact is replaced by a global-artifact-reference (GAR) proxy; replacements answers each "
            "artifact as 'replaced' or 'still_original' with the reason, and promoting the same selection again "
            "replaces the originals still held (the plan's originals_to_replace). dry_run=true "
            "returns the plan — including conflicts, missing_dependencies, group_mapping and "
            "viewpoint_dependencies — without modifying files. conflict_resolutions, "
            "group_mapping_resolutions and viewpoint_resolutions resolve what the plan "
            "reports; exclude_entities prunes the selection. The plan's "
            "leaving_relations lists every relation a promoted entity owns whose target stays in the "
            "engagement, with its outcome: 'rehome' (a symmetric relation moves to the engagement "
            "entity, unasked), or one stated per relation in relation_outcomes as "
            "{connection_id: 'downgrade' | 'leave_behind'} — 'downgrade' writes the association named in "
            "stand_in from the engagement entity, 'leave_behind' keeps no live relation. A relation "
            "with choices and no stated outcome refuses the plan (schema_errors names it); adding its "
            "target to the selection carries the relation along instead. The reference records each original. "
            "Execution plans again: pass the plan_digest the dry run answered, and an execution whose plan "
            "differs is refused naming what changed (nothing is written); accept_current_plan=true carries out "
            "the plan as it then stands. Without either, the answer warns that nothing was compared."
        ),
        annotations=DESTRUCTIVE_LOCAL_WRITE,
        structured_output=True,
    )
