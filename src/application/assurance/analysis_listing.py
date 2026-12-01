"""The assurance store's analyses as a reader may see them, narrowed by what a listing asks for.

Both transports list analyses. One function answers both, so a filter means the same on each; the
exposure policy is applied after the filter, as for nodes (`node_listing`), and paging is the caller's.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.assurance.engagement_assignment import records_no_engagement
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.ports import ConfidentialAssuranceStore

Record = dict[str, object]


@dataclass(frozen=True)
class AnalysisFilter:
    """Which analyses a listing is about. Every field narrows; none set is every visible analysis."""

    method: str | None = None
    status: str | None = None
    #: Only analyses that record no engagement: made before items recorded one, and given to an
    #: engagement by a system administrator (`assign_unassigned`).
    unassigned: bool = False


def list_visible_analyses(
    store: ConfidentialAssuranceStore, policy: AssuranceExposurePolicy, narrowed_by: AnalysisFilter,
) -> tuple[list[Record], int]:
    """The analyses `narrowed_by` selects that the reader may see, and how many it withheld."""
    matched = [
        analysis for analysis in store.list_analyses(method=narrowed_by.method, status=narrowed_by.status)
        if not narrowed_by.unassigned or records_no_engagement(analysis)
    ]
    return policy.filter_analyses(matched)
