"""A completeness report as a page: the verdict per check, and one page of the gaps behind it.

Every completeness profile — STPA, CAST, GRC and the argument-completeness pass — answers one shape:
`{passed, checks: {key: {passed, gap_count, gaps}}, summary}`, the gaps naming every node a check
found wanting. The gaps grow with the analysis, so they are the page; the verdicts, the counts and the
summary describe the whole report and stay on the envelope.

A gap row is `{check, node_id, name}`, in check then node order. Where two reports travel in one
answer — a method's own and the argument pass beside it — the second's checks are named under a
prefix (`case.loss_has_hazard`), so one row shape and one cursor cover both.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.response_shaping import page_body
from src.domain.paging import PageRequest, SortKey, page_after

Report = Mapping[str, object]
GapRow = dict[str, str]

#: The prefix that names an argument-completeness check among a method's own.
CASE_PREFIX = "case."


def _checks_of(report: Report) -> Mapping[str, Mapping[str, object]]:
    checks = report.get("checks")
    return checks if isinstance(checks, Mapping) else {}


def verdicts(report: Report) -> dict[str, object]:
    """`report` with each check's gaps taken out: its verdict and its count stay."""
    return {
        **report,
        "checks": {
            key: {"passed": check.get("passed"), "gap_count": check.get("gap_count")}
            for key, check in _checks_of(report).items()
        },
    }


def gap_rows(report: Report, *, prefix: str = "") -> list[GapRow]:
    """Every gap of every check, one row each, named by its check."""
    rows: list[GapRow] = []
    for key, check in _checks_of(report).items():
        gaps = check.get("gaps")
        for gap in gaps if isinstance(gaps, list) else []:
            rows.append({"check": f"{prefix}{key}", "node_id": str(gap["node_id"]), "name": str(gap.get("name", ""))})
    return rows


def _position(row: GapRow) -> SortKey:
    return (row["check"], row["node_id"])


def completeness_page(
    report: Report, page: PageRequest, *, case: Report | None = None,
) -> dict[str, object]:
    """One page of `report`'s gaps (and `case`'s, prefixed), with every verdict and count of both."""
    rows = sorted(
        [*gap_rows(report), *(gap_rows(case, prefix=CASE_PREFIX) if case is not None else [])],
        key=_position,
    )
    answer = {**verdicts(report), **page_body(page_after(rows, key=_position, limit=page.limit, cursor=page.cursor))}
    return answer if case is None else {**answer, "case": verdicts(case)}
