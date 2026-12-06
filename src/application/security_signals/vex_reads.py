"""What has been judged about the findings a reader is shown: each finding's VEX assessment, read beside it.

A finding row is listed only where the reader sees the finding and its component (`signals_read`), so the row
needs no visibility rule of its own. Its assessment is the engagement's that holds the finding, filtered by the
reader's exposure as every other VEX read is (`visible_assessments`): an engagement assesses an element for
itself, so another engagement's revision of the same pair says nothing about this finding.

The current assessment is the highest visible revision (`current_revisions`). The history is every visible
revision, in the order they were recorded. Both are read once per element and engagement on the page, not once
per row.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from typing import Any, Protocol

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.response_contract import Detail
from src.application.response_shaping import ordered_page, page_body
from src.domain.assurance.vex_assessment import current_revisions
from src.domain.paging import PageRequest


class AnchorAssessmentReads(Protocol):
    """Every revision recorded about one element (the read slice of the VEX store)."""

    def list_anchor_assessments(self, anchor_entity_id: str) -> list[dict[str, Any]]: ...


def visible_assessments(
    anchor_entity_id: str, engagement: str | None, *, store: AnchorAssessmentReads, policy: AssuranceExposurePolicy,
) -> list[dict[str, Any]]:
    """The revisions about the element recorded in `engagement` that `policy`'s reader may see."""
    return policy.filter_security_records([
        row for row in store.list_anchor_assessments(anchor_entity_id) if policy.engagement_of(row) == engagement
    ]).visible


def _assessment(revision: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "status": str(revision["vex_status"]),
        "justification": str(revision.get("justification") or ""),
        "author": str(revision["author"]),
        "revision": int(revision["revision"]),
    }


def _revision(revision: Mapping[str, Any]) -> dict[str, Any]:
    return {**_assessment(revision), "created_at": str(revision["created_at"])}


def _pair(finding: Mapping[str, Any]) -> tuple[str, str]:
    """The (component, vulnerability) pair an assessment of `finding` is keyed by (`signals_read`)."""
    return str(finding["assessed_component_id"]), str(finding["canonical_vulnerability_id"])


class _RevisionsByFinding:
    """The visible revisions of each finding's pair, read once per element and engagement."""

    def __init__(self, store: AnchorAssessmentReads, policy: AssuranceExposurePolicy) -> None:
        self._store, self._policy = store, policy
        self._read: dict[tuple[str, str | None], dict[tuple[str, str], list[dict[str, Any]]]] = {}

    def of(self, finding: Mapping[str, Any]) -> list[dict[str, Any]]:
        where = (str(finding["assessed_entity_id"]), self._policy.engagement_of(finding))
        if where not in self._read:
            self._read[where] = _by_pair(visible_assessments(*where, store=self._store, policy=self._policy))
        return self._read[where].get(_pair(finding), [])


def _by_pair(revisions: Sequence[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Each assessed pair's revisions, in the order they were recorded."""
    held: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in sorted(revisions, key=lambda row: (int(row["revision"]), str(row["assessment_id"]))):
        held.setdefault((str(row["canonical_component_id"]), str(row["canonical_vulnerability_id"])), []).append(row)
    return held


def with_current_assessments(
    findings: Sequence[Mapping[str, Any]], *, store: AnchorAssessmentReads, policy: AssuranceExposurePolicy,
) -> list[dict[str, Any]]:
    """Each finding with `vex_assessment`: its current assessment, or None where nothing visible judged it."""
    revisions = _RevisionsByFinding(store, policy)
    return [
        {**finding, "vex_assessment": _current(revisions.of(finding))}
        for finding in findings
    ]


def with_assessment_history(
    findings: Sequence[Mapping[str, Any]], *, store: AnchorAssessmentReads, policy: AssuranceExposurePolicy,
) -> list[dict[str, Any]]:
    """Each finding with its current assessment and `vex_revisions`, every visible revision in recorded order."""
    revisions = _RevisionsByFinding(store, policy)
    return [
        {**finding, "vex_assessment": _current(held), "vex_revisions": [_revision(row) for row in held]}
        for finding in findings
        for held in (revisions.of(finding),)
    ]


def _current(revisions: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    current = list(current_revisions(revisions).values())
    return _assessment(current[0]) if current else None


#: What a finding row carries at each detail: its current assessment, or that and its revisions.
_ASSESSED_AT: Mapping[Detail, Callable[..., list[dict[str, Any]]]] = {
    "summary": with_current_assessments,
    "full": with_assessment_history,
}


def assessed_findings(
    findings: Sequence[Mapping[str, Any]], detail: Detail, *,
    store: AnchorAssessmentReads, policy: AssuranceExposurePolicy,
) -> list[dict[str, Any]]:
    """The findings of a listing's page as every transport answers them, at `detail`."""
    return _ASSESSED_AT[detail](findings, store=store, policy=policy)


def assessed_findings_page(
    findings: Sequence[Mapping[str, Any]], page: PageRequest, detail: Detail, *,
    store: AnchorAssessmentReads | None, policy: AssuranceExposurePolicy,
) -> dict[str, object]:
    """One page of a findings listing, by finding id, each row with what has been judged about it.

    The one read both transports answer a findings listing with. Assessments are read for the page's rows
    only; without a VEX store beside the snapshots the rows are listed as they are.
    """
    listed = ordered_page(findings, page, by=("finding_id",))
    if store is None:
        return page_body(listed)
    return page_body(replace(listed, items=tuple(assessed_findings(listed.items, detail, store=store, policy=policy))))
