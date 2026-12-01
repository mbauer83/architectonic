"""Audited VEX mutation use case.

One immutable revision per call, validated by the domain rules (suppressing
statuses require a justification; author required), keyed run-independently
by (anchor, canonical component incl. version, canonical vulnerability). The
store lands the revision and its audit record in one transaction. Alias merges
repoint assessment history without losing it (store-side).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence

from src.application.assurance.write_clearance import engagement_of, written_engagement
from src.domain.assurance.vex_assessment import VexValidationError, validate_assessment


class ActiveSnapshots(Protocol):
    def get_active_snapshot(self, anchor_entity_id: str) -> Mapping[str, Any] | None: ...


class VexWriteStore(Protocol):
    def record_vex_assessment(
        self,
        *,
        anchor_entity_id: str,
        canonical_component_id: str,
        canonical_vulnerability_id: str,
        vex_status: str,
        justification: str,
        author: str,
        source: str = "",
        engagement: str | None = None,
    ) -> Mapping[str, Any]: ...

    def list_vex_revisions(
        self, *, anchor_entity_id: str, canonical_component_id: str, canonical_vulnerability_id: str,
    ) -> Sequence[Mapping[str, Any]]: ...


@dataclass(frozen=True)
class RecordVexRequest:
    anchor_entity_id: str
    canonical_component_id: str  # includes the exact version (purl form)
    canonical_vulnerability_id: str
    vex_status: str
    justification: str
    author: str
    source: str = ""


@dataclass(frozen=True)
class VexRecorded:
    assessment_id: str
    revision: int
    created_at: str


@dataclass(frozen=True)
class VexInvalid:
    errors: tuple[VexValidationError, ...]


VexResult = VexRecorded | VexInvalid


_ANOTHER_ENGAGEMENTS = (
    "this anchor's security signals belong to another engagement than this one. Security records are kept per "
    "engagement: an assessment is made from the engagement whose snapshot it assesses."
)


def record_vex_assessment(
    request: RecordVexRequest, *, store: VexWriteStore, snapshots: ActiveSnapshots,
) -> VexResult:
    """Append one revision, recorded under the engagement the request addressed. Refused where the anchor's
    active snapshot, or the pair's assessment so far, is another engagement's (0.13.0)."""
    errors = list(validate_assessment(request.vex_status, request.justification, request.author))
    for field_name in ("anchor_entity_id", "canonical_component_id", "canonical_vulnerability_id"):
        if not getattr(request, field_name).strip():
            errors.append(VexValidationError(field=field_name, message=f"{field_name} is required"))
    if errors:
        return VexInvalid(errors=tuple(errors))
    if not _assessed_here(request, store, snapshots):
        return VexInvalid(errors=(VexValidationError(field="anchor_entity_id", message=_ANOTHER_ENGAGEMENTS),))
    row = store.record_vex_assessment(
        anchor_entity_id=request.anchor_entity_id,
        canonical_component_id=request.canonical_component_id,
        canonical_vulnerability_id=request.canonical_vulnerability_id,
        vex_status=request.vex_status,
        justification=request.justification,
        author=request.author,
        source=request.source,
        engagement=written_engagement(),
    )
    return VexRecorded(
        assessment_id=str(row["assessment_id"]),
        revision=int(row["revision"]),  # type: ignore[call-overload]
        created_at=str(row["created_at"]),
    )


def _assessed_here(request: RecordVexRequest, store: VexWriteStore, snapshots: ActiveSnapshots) -> bool:
    """Whether the snapshot assessed and the pair's earlier revisions are of the engagement the request
    addressed; the system's own work, which addresses none, assesses any."""
    here = written_engagement()
    if here is None:
        return True
    earlier = store.list_vex_revisions(
        anchor_entity_id=request.anchor_entity_id, canonical_component_id=request.canonical_component_id,
        canonical_vulnerability_id=request.canonical_vulnerability_id,
    )
    active = snapshots.get_active_snapshot(request.anchor_entity_id)
    return all(engagement_of(record) == here for record in (*earlier, *([active] if active is not None else [])))
