"""What planning a promotion answers, and what executing one does: the plan, its conflicts and the result.

The vocabulary `plan_promotion` (`promote_to_enterprise`) fills and `promote_execute` acts on, kept apart
from the planning itself so either can be read without the other.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from src.domain.verification_findings import Issue
from src.infrastructure.write.artifact_write._promote_groups import GroupMappingEntry
from src.infrastructure.write.artifact_write._promote_viewpoints import ViewpointDependency
from src.infrastructure.write.artifact_write.promote_leaving_relations import LeavingRelation
from src.infrastructure.write.artifact_write.promote_reference_closure import MissingDependency
from src.infrastructure.write.artifact_write.promote_replacements import ReferenceReplacement
from src.infrastructure.write.artifact_write.promote_structural_closure import StructuralClosureRequirement


@dataclass
class PromotionConflict:
    """An engagement entity that matches an enterprise entity by type+name."""

    engagement_id: str
    enterprise_id: str
    artifact_type: str
    engagement_name: str
    enterprise_name: str
    engagement_fields: dict[str, Any]
    enterprise_fields: dict[str, Any]


@dataclass
class DocPromotionConflict:
    """An engagement document that matches an enterprise document by doc_type+title."""

    engagement_id: str
    enterprise_id: str
    doc_type: str
    engagement_title: str
    enterprise_title: str


@dataclass
class DiagramPromotionConflict:
    """An engagement diagram that matches an enterprise diagram by diagram_type+name."""

    engagement_id: str
    enterprise_id: str
    diagram_type: str
    engagement_name: str
    enterprise_name: str


@dataclass
class ConflictResolution:
    engagement_id: str
    strategy: Literal["accept_engagement", "accept_enterprise", "merge"]
    merged_fields: dict[str, Any] | None = None


@dataclass
class PromotionPlan:
    root_entity: str
    entities_to_add: list[str]
    conflicts: list[PromotionConflict]
    connection_ids: list[str]
    already_in_enterprise: list[str]
    warnings: list[str]
    documents_to_add: list[str] = field(default_factory=list)
    diagrams_to_add: list[str] = field(default_factory=list)
    #: Library icons the promoted diagrams show that only the engagement holds; carried along (D6).
    icons_to_add: list[str] = field(default_factory=list)
    #: Engagement icon → the enterprise icon with the same picture, which the promoted diagrams name instead.
    icons_held_by_picture: dict[str, str] = field(default_factory=dict)
    doc_conflicts: list[DocPromotionConflict] = field(default_factory=list)
    diagram_conflicts: list[DiagramPromotionConflict] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)
    structural_closure: list[StructuralClosureRequirement] = field(default_factory=list)
    group_mapping: list[GroupMappingEntry] = field(default_factory=list)
    available_enterprise_groups: list[dict[str, str]] = field(default_factory=list)
    type_closure_additions: list[str] = field(default_factory=list)
    type_closure_reasons: dict[str, str] = field(default_factory=dict)
    broken_type_closure: list[str] = field(default_factory=list)
    viewpoint_dependencies: list[ViewpointDependency] = field(default_factory=list)
    missing_dependencies: list[MissingDependency] = field(default_factory=list)
    #: Open advice on the entities this would carry. Shown, never blocking — not a schema error.
    advice: list[Issue] = field(default_factory=list)
    #: Owned relations whose other end stays in the engagement, each with its outcome; one with none
    #: refuses the plan (`promote_leaving_relations`).
    leaving_relations: list[LeavingRelation] = field(default_factory=list)
    #: Selected artifacts the enterprise holds under the same id while the engagement still holds the
    #: original: an earlier promotion that did not complete. Executing replaces each with a reference.
    originals_to_replace: list[str] = field(default_factory=list)


@dataclass
class PromotionResult:
    plan: PromotionPlan
    executed: bool
    copied_files: list[str] = field(default_factory=list)
    updated_files: list[str] = field(default_factory=list)
    verification_errors: list[str] = field(default_factory=list)
    rolled_back: bool = False
    #: How the engagement repository now addresses what it promoted, one reference per artifact.
    #:
    #: Stated as data because it is the answer to the question a caller has next — the promoted
    #: artifact is no longer theirs to edit, and the reference is what they edit instead. It was
    #: previously only in `updated_files`, inside the prose "[created GAR] <id>", so anyone needing
    #: it had to parse a log line the writer never promised to keep.
    created_references: list[str] = field(default_factory=list)
    #: Each artifact the engagement's side concerned, by outcome: replaced by a reference, or still an original.
    replacements: list[ReferenceReplacement] = field(default_factory=list)
