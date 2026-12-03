"""Audited VEX mutation use case.

One immutable revision per call, validated by the domain rules (suppressing
statuses require a justification; author required), keyed run-independently
by (anchor, canonical component incl. version, canonical vulnerability). The
store lands the revision and its audit record in one transaction. Alias merges
repoint assessment history without losing it (store-side).

Each engagement assesses an element for itself, as it holds its own active snapshot of it: a revision is
recorded under the engagement the request addressed and numbered within that engagement's assessments.

An assessment is about a finding: one vulnerability in one component at one anchor. It is read and recorded
only where the caller sees such a finding — of their engagement, the finding and its component both within
their clearance — and is otherwise not there (`VexNothingAssessed`), exactly as the vulnerability's impact is
not. The assessment's own level does not decide this: it says what was judged about a record that may be
more sensitive than the judgement, and a revision number alone tells that somebody judged it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol, Sequence

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.write_clearance import engagement_of, may_classify, within_reach, written_engagement
from src.application.security_signals.vulnerability_impact import readable_findings
from src.domain.assurance.vex_assessment import VexValidationError, assessed_component_key, validate_assessment


class AssessedFindings(Protocol):
    """The findings an assessment can be about (the reverse-lookup slice of the snapshot store)."""

    def list_findings_for_vulnerability(self, canonical_id: str) -> list[dict[str, Any]]: ...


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


@dataclass(frozen=True)
class VexNothingAssessed:
    """The caller sees no finding of the vulnerability in the component at the anchor."""

    message: str = "No finding of that vulnerability in that component is known for this element."


VexResult = VexRecorded | VexInvalid | VexNothingAssessed


def _of_the_pair(
    rows: Sequence[Mapping[str, Any]], anchor_entity_id: str, canonical_component_id: str,
) -> list[Mapping[str, Any]]:
    """The findings among `rows` at the anchor, in the component a revision for it is keyed by."""
    return [
        row for row in rows
        if str(row["anchor_entity_id"]) == anchor_entity_id
        and assessed_component_key(row.get("component_purl"), row.get("canonical_component_id"))
        == canonical_component_id
    ]


def _written_here(finding: Mapping[str, Any]) -> bool:
    """Whether the current writer sees `finding` and would assess it under its own engagement: it and its
    component are within their reach, and it is of the engagement the request addressed."""
    here = written_engagement()
    return (
        within_reach(finding) and may_classify(finding.get("component_tlp"))
        and (here is None or engagement_of(finding) == here)
    )


def list_vex_revisions(
    anchor_entity_id: str, canonical_component_id: str, canonical_vulnerability_id: str, *,
    store: VexWriteStore, findings: AssessedFindings, policy: AssuranceExposurePolicy,
) -> list[Mapping[str, Any]] | VexNothingAssessed:
    """The revisions `policy`'s reader may read for one finding, or that they see no such finding."""
    seen = readable_findings(findings.list_findings_for_vulnerability(canonical_vulnerability_id), policy)
    if not _of_the_pair(seen, anchor_entity_id, canonical_component_id):
        return VexNothingAssessed()
    revisions = store.list_vex_revisions(
        anchor_entity_id=anchor_entity_id, canonical_component_id=canonical_component_id,
        canonical_vulnerability_id=canonical_vulnerability_id,
    )
    return list(policy.filter_security_records([dict(revision) for revision in revisions]).visible)


def record_vex_assessment(
    request: RecordVexRequest, *, store: VexWriteStore, findings: AssessedFindings,
) -> VexResult:
    """Append one revision, recorded under the engagement the request addressed and numbered within it."""
    errors = list(validate_assessment(request.vex_status, request.justification, request.author))
    for field_name in ("anchor_entity_id", "canonical_component_id", "canonical_vulnerability_id"):
        if not getattr(request, field_name).strip():
            errors.append(VexValidationError(field=field_name, message=f"{field_name} is required"))
    if errors:
        return VexInvalid(errors=tuple(errors))
    assessed = _of_the_pair(
        findings.list_findings_for_vulnerability(request.canonical_vulnerability_id),
        request.anchor_entity_id, request.canonical_component_id,
    )
    if not any(_written_here(finding) for finding in assessed):
        return VexNothingAssessed()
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

