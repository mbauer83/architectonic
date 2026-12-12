"""Resolving a promoted entity the enterprise repository already holds: which version of the entity is kept,
and what becomes of the relations the engagement's entity owned.

Whichever version is kept, the engagement's entity is replaced by a reference to the enterprise's, so its
relations are held to the rule of every promotion (`promote_leaving_relations`): none is dropped because
nothing asked. A relation whose target the enterprise holds goes along and is owned by the enterprise entity
(`carry_owned_relations`); one whose target stays in the engagement has the outcome its plan states.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from src.domain.artifact_id import connection_id, stable_id
from src.infrastructure.write.artifact_write._promote_file_ops import OnLeaving, TargetResolver, rewrite_outgoing
from src.infrastructure.write.artifact_write.parse_existing import (
    parse_entity_file,
    parse_outgoing_file,
    parse_outgoing_text,
)
from src.infrastructure.write.artifact_write.promote_to_enterprise import ConflictResolution
from src.infrastructure.write.artifact_write.relation_carry import CarriedRelation, carry_relations
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX
from src.infrastructure.write.artifact_write.repository_files import write_file


class _ConflictHandler(Protocol):
    #: Whether the engagement's statement of a relation replaces the enterprise's where both state it.
    engagement_wins: bool

    def handle(self, conflict: Any, ent_root: Path, registry: Any, result: Any, backups: Any) -> None: ...


@dataclass
class _AcceptEnterpriseHandler:
    engagement_wins: bool = False

    def handle(self, conflict: Any, ent_root: Path, registry: Any, result: Any, backups: Any) -> None:
        pass


@dataclass
class _AcceptEngagementHandler:
    engagement_wins: bool = True

    def handle(self, conflict: Any, ent_root: Path, registry: Any, result: Any, backups: Any) -> None:
        replace_enterprise_content(conflict, ent_root, registry, result, backups)


@dataclass
class _MergeHandler:
    merged_fields: dict[str, Any]
    engagement_wins: bool = False

    def handle(self, conflict: Any, ent_root: Path, registry: Any, result: Any, backups: Any) -> None:
        apply_merge(conflict, ent_root, registry, self.merged_fields, result, backups)


def build_handler(resolution: ConflictResolution) -> _ConflictHandler | None:
    match resolution.strategy:
        case "accept_enterprise":
            return _AcceptEnterpriseHandler()
        case "accept_engagement":
            return _AcceptEngagementHandler()
        case "merge" if resolution.merged_fields:
            return _MergeHandler(merged_fields=resolution.merged_fields)
        case _:
            return None


def replace_enterprise_content(
    conflict: Any,
    ent_root: Path,
    registry: Any,
    result: Any,
    backups: list[Any],
) -> None:
    ent_path = registry.find_file_by_id(conflict.enterprise_id)
    eng_path = registry.find_file_by_id(conflict.engagement_id)
    if not ent_path or not eng_path:
        result.plan.warnings.append(f"Could not find files for conflict {conflict.engagement_id}")
        return
    content = eng_path.read_text(encoding="utf-8").replace(conflict.engagement_id, conflict.enterprise_id, 1)
    backups.append((ent_path, ent_path.read_bytes()))
    ent_path.write_text(content, encoding="utf-8")
    result.updated_files.append(str(ent_path.relative_to(ent_root)))


def carry_owned_relations(
    conflict: Any,
    ent_root: Path,
    registry: Any,
    result: Any,
    backups: list[Any],
    *,
    resolve_target: TargetResolver,
    on_leaving: OnLeaving,
    engagement_wins: bool,
) -> None:
    """Give the enterprise entity each relation the engagement's entity owned to a target the enterprise holds.

    A relation both state is one relation: the enterprise's statement stands unless the engagement's version
    of the entity was accepted, and the statement that is not kept is named in the plan's warnings. A relation
    whose target stays in the engagement is `on_leaving`'s, as in any promotion."""
    ent_path = registry.find_file_by_id(conflict.enterprise_id)
    eng_path = registry.find_file_by_id(conflict.engagement_id)
    owned = eng_path.with_suffix(OUTGOING_SUFFIX) if eng_path else None
    if not ent_path or owned is None or not owned.is_file():
        return
    named_there = rewrite_outgoing(
        owned.read_bytes().decode("utf-8"), resolve_target=resolve_target, on_leaving=on_leaving,
    )
    held = ent_path.with_suffix(OUTGOING_SUFFIX)
    stated = {
        (str(one["connection_type"]), stable_id(str(one["target_entity"])))
        for one in (parse_outgoing_file(held).connections if held.is_file() else [])
    }
    carried: list[CarriedRelation] = []
    for section in parse_outgoing_text(named_there).connections:
        conn_type, target = str(section["connection_type"]), str(section["target_entity"])
        relation = connection_id(conflict.enterprise_id, target, conn_type)
        if (conn_type, stable_id(target)) in stated:
            kept, other = ("engagement", "enterprise") if engagement_wins else ("enterprise", "engagement")
            result.plan.warnings.append(
                f"Both versions of {conflict.enterprise_name} state the relation {relation}: the {kept}'s "
                f"statement is kept, the {other}'s is not."
            )
            if not engagement_wins:
                continue
        carried.append(CarriedRelation(relation, dict(section)))
    if not carried:
        return
    backups.append((held, held.read_bytes() if held.is_file() else None))
    carry_relations(held, source_entity=conflict.enterprise_id, carried=carried)
    result.updated_files.append(str(held.relative_to(ent_root)))


def apply_merge(
    conflict: Any,
    ent_root: Path,
    registry: Any,
    merged_fields: dict[str, Any],
    result: Any,
    backups: list[Any],
) -> None:
    from src.application.modeling.artifact_write_formatting import format_entity_markdown
    from src.domain.modules.module_types import EntityTypeName
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.boundary import modification_stamp

    ent_path = registry.find_file_by_id(conflict.enterprise_id)
    if not ent_path:
        result.plan.warnings.append(f"Enterprise file not found for merge: {conflict.enterprise_id}")
        return
    parsed = parse_entity_file(ent_path)
    fm = dict(parsed.frontmatter)
    get_module_registry().get_entity_type(EntityTypeName(conflict.artifact_type))
    content = format_entity_markdown(
        artifact_id=conflict.enterprise_id,
        artifact_type=conflict.artifact_type,
        name=merged_fields.get("name", fm.get("name", "")),
        version=merged_fields.get("version", fm.get("version", "0.1.0")),
        status=merged_fields.get("status", fm.get("status", "draft")),
        last_updated=modification_stamp(),
        keywords=merged_fields.get("keywords", fm.get("keywords")),
        summary=merged_fields.get("summary", parsed.summary),
        properties=merged_fields.get("properties", parsed.properties),
        notes=merged_fields.get("notes", parsed.notes),
        display_section_id=parsed.display_section_id,
        display_content=parsed.display_content,
    )
    backups.append((ent_path, ent_path.read_bytes()))
    ent_path.write_text(content, encoding="utf-8")
    result.updated_files.append(str(ent_path.relative_to(ent_root)))


def resolve_simple_conflict(
    dc: Any,
    kind: str,
    eng_root: Path,
    ent_root: Path,
    registry: Any,
    result: Any,
    backups: list[Any],
    resolutions: dict[str, Any],
) -> None:
    res = resolutions.get(dc.engagement_id)
    if res and res.strategy == "accept_engagement":
        eng_path = registry.find_file_by_id(dc.engagement_id)
        ent_path = registry.find_file_by_id(dc.enterprise_id)
        if not eng_path or not ent_path:
            result.plan.warnings.append(f"Could not find files for conflict {dc.engagement_id}")
            return
        content = eng_path.read_text(encoding="utf-8").replace(dc.engagement_id, dc.enterprise_id, 1)
        backups.append((ent_path, ent_path.read_bytes()))
        write_file(ent_path, content)
        result.updated_files.append(str(ent_path.relative_to(ent_root)))
    elif res and res.strategy not in ("accept_enterprise", None):
        result.plan.warnings.append(f"Merge not supported for {kind}s; skipping {dc.engagement_id}")
