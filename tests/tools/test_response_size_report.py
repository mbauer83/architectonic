"""The response-size report's table: the answers closest to their budget first.

The report measured against a live fixture backend is held in `test_budgets_hold_when_content_grows`,
which measures the base and the grown fixture once each and asserts every claim over them.
"""

from __future__ import annotations

from tools.quality.response_size_report import MeasuredAnswer, ResponseSizeReport


def test_the_table_ranks_the_answers_closest_to_their_budget_first() -> None:
    report = ResponseSizeReport(
        answers=[
            MeasuredAnswer("mcp", "small", "item", 10, 100),
            MeasuredAnswer("rest", "large", "catalog", 150, 100),
            MeasuredAnswer("rest", "image", "export", 5_000, None, "unbudgeted"),
        ],
        unaddressed=[],
        failures=[],
    )

    rows = report.table().splitlines()[2:]

    assert [row.split(" | ")[1] for row in rows] == ["large", "small", "image"]
    assert [answer.operation for answer in report.over_budget()] == ["large"]
