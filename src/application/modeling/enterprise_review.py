"""What a reviewer of the enterprise repository is shown of one changed artifact, field by field.

A review branch changes artifacts of the enterprise repository. What a reviewer is shown of each is what
the proposer was shown of their change (`change_overview`): the artifact by its name, and per field what
upstream says now beside what the branch would make it say, compared through `comparable`, the one
normalisation the change lifecycle decides "differs" by. A field with no single line to show is named,
with no value invented for it; a diagram, whose fields are nested documents, is named as changed. A field
neither side says anything in — absent on one, empty on the other — is no change: an added artifact is
shown by what it says, not by every field it could have filled.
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


def changed_fields(before: ReviewedRecord | None, after: ReviewedRecord | None) -> tuple[FieldChange, ...]:
    """Per field the branch changes, what `before` says beside what `after` would make it say."""
    return _fields(_values(before), _values(after))


def _values(record: ReviewedRecord | None) -> Mapping[str, Any]:
    readable = record if isinstance(record, EntityRecord | DocumentRecord) else None
    return current_values_of(readable) or {}


def _fields(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[FieldChange, ...]:
    return tuple(
        FieldChange(field, _as_text(before.get(field)), _as_text(after.get(field)))
        for field in sorted({*before, *after})
        if _said(before.get(field)) != _said(after.get(field))
    )


def _said(value: Any) -> Any:
    """What a field says, for comparison: None where it is absent or empty, so the two read as one."""
    normal = comparable(value)
    return None if normal in ("", ()) else normal


def _as_text(value: Any) -> str | None:
    return value if isinstance(value, str) else None

