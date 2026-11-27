"""A completeness report as a page: verdicts on the envelope, the gaps behind them one page at a time."""

from __future__ import annotations

from src.application.verification.completeness_page import completeness_page
from src.domain.paging import PageRequest


def _report(**gaps_by_check: int) -> dict[str, object]:
    checks = {
        key: {"passed": count == 0, "gap_count": count,
              "gaps": [{"node_id": f"N@{key}.{i:02d}", "name": f"{key} {i}"} for i in range(count)]}
        for key, count in gaps_by_check.items()
    }
    return {"passed": not any(gaps_by_check.values()), "checks": checks, "summary": "s"}


def test_walking_the_pages_visits_every_gap_once_and_the_verdicts_stay_whole() -> None:
    report = _report(a=7, b=0, c=5)
    seen: list[tuple[str, str]] = []
    cursor: str | None = None
    while True:
        page = completeness_page(report, PageRequest(limit=3, cursor=cursor))
        seen.extend((row["check"], row["node_id"]) for row in page["items"])  # type: ignore[union-attr]
        assert page["checks"] == {
            "a": {"passed": False, "gap_count": 7}, "b": {"passed": True, "gap_count": 0},
            "c": {"passed": False, "gap_count": 5},
        }
        cursor = page["next_cursor"]  # type: ignore[assignment]
        if cursor is None:
            break

    assert len(seen) == len(set(seen)) == page["total"] == 12


def test_the_argument_pass_travels_beside_the_method_report_under_its_own_prefix() -> None:
    page = completeness_page(_report(a=1), PageRequest(), case=_report(loss_has_hazard=2))

    assert {row["check"] for row in page["items"]} == {"a", "case.loss_has_hazard"}  # type: ignore[union-attr]
    assert page["case"] == {"passed": False, "checks": {"loss_has_hazard": {"passed": False, "gap_count": 2}},
                            "summary": "s"}
