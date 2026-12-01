"""The analysis and node listings narrowed to the items that record no engagement (7.5).

Both narrow by `records_no_engagement`, the predicate of what `assign_unassigned` gives an engagement, and
apply the exposure policy after the filter. Driven over a store the test owns, so its counts are its own.
"""

from __future__ import annotations

from typing import Any

from src.application.assurance.analysis_listing import AnalysisFilter, list_visible_analyses
from src.application.assurance.engagement_assignment import records_no_engagement
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.node_listing import NodeFilter, list_visible_nodes
from src.domain.paging import PageRequest


class _Store:
    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = records

    def list_analyses(self, *, method: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        return [r for r in self.records if method is None or r["method"] == method]

    def list_nodes(self, **_narrowing: Any) -> list[dict[str, Any]]:
        return list(self.records)


def _record(index: int, engagement: str | None, tlp: str = "TLP:GREEN") -> dict[str, Any]:
    return {
        "analysis_id": f"ANA@{index}", "node_id": f"HAZ@{index}", "node_type": "hazard", "name": f"Item {index}",
        "method": "STPA", "status": "draft", "tlp": tlp, "engagement": engagement,
        "created_at": "2026-01-01", "updated_at": f"2026-01-0{index}",
    }


_EVERYONE = AssuranceExposurePolicy("TLP:RED", True)
_GREEN = AssuranceExposurePolicy("TLP:GREEN", True)


def test_an_item_with_no_or_an_empty_engagement_is_unassigned() -> None:
    assert records_no_engagement({"engagement": None})
    assert records_no_engagement({"engagement": ""})
    assert records_no_engagement({})
    assert not records_no_engagement({"engagement": "ENG"})


def test_the_analysis_listing_keeps_only_the_unassigned_when_asked() -> None:
    store = _Store([_record(1, None), _record(2, "ENG"), _record(3, None)])

    narrowed, _ = list_visible_analyses(store, _EVERYONE, AnalysisFilter(unassigned=True))  # type: ignore[arg-type]
    everything, _ = list_visible_analyses(store, _EVERYONE, AnalysisFilter())  # type: ignore[arg-type]

    assert [a["analysis_id"] for a in narrowed] == ["ANA@1", "ANA@3"]
    assert len(everything) == 3


def test_the_filter_is_applied_before_the_exposure_policy() -> None:
    store = _Store([_record(1, None), _record(2, None, tlp="TLP:RED")])

    visible, withheld = list_visible_analyses(store, _GREEN, AnalysisFilter(unassigned=True))  # type: ignore[arg-type]

    assert [a["analysis_id"] for a in visible] == ["ANA@1"]
    assert withheld == 1


def test_the_node_listing_keeps_only_the_unassigned_when_asked() -> None:
    store = _Store([_record(1, None), _record(2, "ENG")])

    listing = list_visible_nodes(
        store, _EVERYONE, NodeFilter(unassigned=True), sort="updated_at", order="desc",  # type: ignore[arg-type]
        page=PageRequest(10, None),
    )

    assert [n["node_id"] for n in listing.page.items] == ["HAZ@1"]
    assert listing.page.total == 1
