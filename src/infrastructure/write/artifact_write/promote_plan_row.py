"""A promotion plan, and what carrying one out did, as every surface answers them.

One row for REST and MCP: the two were written out twice and had come apart — the tool answered the relations
that go along under another name and left out the group mapping and the viewpoint dependencies its own
arguments resolve.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from src.application.verification._issue_serialization import as_issue_dict, diagnostic_texts
from src.application.verification.advice_report import advice_kinds
from src.infrastructure.write.artifact_write.promote_leaving_relations import leaving_relation_rows
from src.infrastructure.write.artifact_write.promote_plan_digest import plan_digest
from src.infrastructure.write.artifact_write.promote_to_enterprise import PromotionPlan, PromotionResult


def promotion_plan_row(plan: PromotionPlan, roots: tuple[Path, Path]) -> dict[str, Any]:
    """`plan` as it is answered; paths in its findings are named within `roots` (engagement, enterprise)."""
    eng_root, ent_root = roots
    return {
        "entities_to_add": plan.entities_to_add,
        "conflicts": [
            {
                "engagement_id": c.engagement_id,
                "enterprise_id": c.enterprise_id,
                "artifact_type": c.artifact_type,
                "engagement_name": c.engagement_name,
                "enterprise_name": c.enterprise_name,
                "engagement_fields": c.engagement_fields,
                "enterprise_fields": c.enterprise_fields,
            }
            for c in plan.conflicts
        ],
        "connection_ids": plan.connection_ids,
        "already_in_enterprise": plan.already_in_enterprise,
        "documents_to_add": plan.documents_to_add,
        "diagrams_to_add": plan.diagrams_to_add,
        "icons_to_add": plan.icons_to_add,
        "icons_held_by_picture": plan.icons_held_by_picture,
        "doc_conflicts": [
            {
                "engagement_id": c.engagement_id,
                "enterprise_id": c.enterprise_id,
                "doc_type": c.doc_type,
                "engagement_title": c.engagement_title,
                "enterprise_title": c.enterprise_title,
            }
            for c in plan.doc_conflicts
        ],
        "diagram_conflicts": [
            {
                "engagement_id": c.engagement_id,
                "enterprise_id": c.enterprise_id,
                "diagram_type": c.diagram_type,
                "engagement_name": c.engagement_name,
                "enterprise_name": c.enterprise_name,
            }
            for c in plan.diagram_conflicts
        ],
        "warnings": diagnostic_texts(plan.warnings, (eng_root, ent_root)),
        "schema_errors": diagnostic_texts(plan.schema_errors, (eng_root, ent_root)),
        # Open advice on what would be promoted: shown in the dry run, never blocking.
        "advice": [as_issue_dict(issue, roots=(eng_root, ent_root)) for issue in plan.advice],
        "advice_kinds": advice_kinds(plan.advice),
        "structural_closure": [
            {
                "entity_id": r.entity_id,
                "entity_name": r.entity_name,
                "kind": r.kind,
                "missing": [
                    {"artifact_id": m.artifact_id, "name": m.name, "artifact_type": m.artifact_type}
                    for m in r.missing
                ],
            }
            for r in plan.structural_closure
        ],
        "group_mapping": [
            {
                "engagement_slug": m.engagement_slug,
                "engagement_group_id": m.engagement_group_id,
                "match_status": m.match_status,
                "enterprise_slug": m.enterprise_slug,
                "enterprise_group_id": m.enterprise_group_id,
            }
            for m in plan.group_mapping
        ],
        "available_enterprise_groups": plan.available_enterprise_groups,
        "viewpoint_dependencies": [
            {
                "target_id": d.target_id,
                "target_kind": d.target_kind,
                "slug": d.slug,
                "pinned_version": d.pinned_version,
                "status": d.status,
                "enterprise_version": d.enterprise_version,
            }
            for d in plan.viewpoint_dependencies
        ],
        "missing_dependencies": [
            {
                "artifact_id": m.artifact_id,
                "name": m.name,
                "record_type": m.record_type,
                "required_by": m.required_by,
                "kind": m.kind,
            }
            for m in plan.missing_dependencies
        ],
        "leaving_relations": leaving_relation_rows(plan.leaving_relations),
        "originals_to_replace": plan.originals_to_replace,
        "plan_digest": plan_digest(plan),
    }


def promotion_result_row(result: PromotionResult, roots: tuple[Path, Path]) -> dict[str, Any]:
    """What carrying a plan out did. The warnings are the plan's as they stand afterwards: execution adds
    to them, so they are read again here."""
    return {
        "executed": result.executed,
        "copied_files": result.copied_files,
        "updated_files": result.updated_files,
        "created_references": result.created_references,
        "replacements": [asdict(one) for one in result.replacements],
        "verification_errors": diagnostic_texts(result.verification_errors, roots),
        "rolled_back": result.rolled_back,
        "plan_digest": plan_digest(result.plan),
        "warnings": diagnostic_texts(result.plan.warnings, roots),
    }
