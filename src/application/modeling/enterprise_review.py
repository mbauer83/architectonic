"""An open review of the enterprise repository, as someone deciding it needs to read it.

A review branch changes artifacts of the enterprise repository. What a reviewer is shown of each is what
the proposer was shown of their change (`change_overview`): the artifact by its name, and per field what
upstream says now beside what the branch would make it say, compared through `comparable`, the one
normalisation the change lifecycle decides "differs" by. A field with no single line to show is named,
with no value invented for it; a diagram, whose fields are nested documents, is named as changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from src.application.modeling.edit_field_values import comparable
from src.application.modeling.integration_detection import current_values_of
from src.domain.ontology_representation.artifact_types import DiagramRecord, DocumentRecord, EntityRecord

ReviewedRecord = EntityRecord | DocumentRecord | DiagramRecord
ChangeStatus = Literal["added", "changed", "removed"]


@dataclass(frozen=True, slots=True)
class FieldChange:
    """One field the branch changes: what upstream says, and what the branch says. None: no line to show."""

    field: str
    before: str | None
    after: str | None


@dataclass(frozen=True, slots=True)
class ReviewedChange:
    """One artifact a review branch adds, changes or removes."""

    artifact_id: str
    name: str
    kind: str
    status: ChangeStatus
    fields: tuple[FieldChange, ...]


@dataclass(frozen=True, slots=True)
class OpenReview:
    """One review branch and what it changes, artifact by artifact."""

    branch: str
    tip: str
    changes: tuple[ReviewedChange, ...]


def reviewed_change(before: ReviewedRecord | None, after: ReviewedRecord | None) -> ReviewedChange | None:
    """What the branch does to one artifact, read on both sides; None where it is on neither."""
    either = after or before
    if either is None:
        return None
    status: ChangeStatus = "added" if before is None else "removed" if after is None else "changed"
    return ReviewedChange(
        artifact_id=either.artifact_id, name=_name_of(either), kind=_kind_of(either), status=status,
        fields=_fields(_values(before), _values(after)),
    )


def _values(record: ReviewedRecord | None) -> Mapping[str, Any]:
    readable = record if isinstance(record, EntityRecord | DocumentRecord) else None
    return current_values_of(readable) or {}


def _fields(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[FieldChange, ...]:
    return tuple(
        FieldChange(field, _as_text(before.get(field)), _as_text(after.get(field)))
        for field in sorted({*before, *after})
        if comparable(before.get(field)) != comparable(after.get(field))
    )


def _name_of(record: ReviewedRecord) -> str:
    return record.title if isinstance(record, DocumentRecord) else record.name


def _kind_of(record: ReviewedRecord) -> str:
    match record:
        case EntityRecord():
            return "entity"
        case DocumentRecord():
            return "document"
        case DiagramRecord():
            return "diagram"


def _as_text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def review_position(review: OpenReview) -> tuple[str]:
    """Where a review sits in the order both surfaces list them: by its branch, which names when it was opened."""
    return (review.branch,)


def review_row(review: OpenReview) -> dict[str, object]:
    """A review as both surfaces list it."""
    return {
        "branch": review.branch,
        "tip": review.tip,
        "changes": [
            {
                "artifact_id": change.artifact_id, "name": change.name, "kind": change.kind, "status": change.status,
                "fields": [{"field": f.field, "before": f.before, "after": f.after} for f in change.fields],
            }
            for change in review.changes
        ],
    }
