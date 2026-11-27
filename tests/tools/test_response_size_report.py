"""The dynamic half of the response-budget gate, in report mode: every read measured, nothing failed for size.

Against a real fixture backend, because what is measured is what the transports send: the MCP tool
result as the client receives it, and the REST body with the `X-Response-Bytes` the backend states.
The table is written and printed; no answer fails here for being over its budget. That is the
enforcement stage's assertion, and asserting it now would fail on catalogs nobody has slimmed yet.

What does fail: a read the walk could reach and that answered wrongly, a budgeted REST success whose
stated size is not its body's, and an MCP read the conformance walk calls that went unmeasured.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.mcp.conformance import READ_CALLS
from tools.quality.fixture_backend import fixture_backend
from tools.quality.response_size_report import MeasuredAnswer, ResponseSizeReport, measure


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


@pytest.mark.slow_walk
def test_every_read_the_walks_reach_is_measured_against_its_budget(tmp_path: Path) -> None:
    with fixture_backend() as backend:
        report = measure(backend)

    table = tmp_path / "response-sizes.md"
    table.write_text(report.table(), encoding="utf-8")
    print(f"\n{report.table()}\nnot addressed: {report.unaddressed}")

    assert report.failures == [], report.failures
    measured_tools = {answer.operation for answer in report.answers if answer.surface == "mcp"}
    unaddressed_tools = {gap.split("/")[1].split(":")[0] for gap in report.unaddressed if gap.startswith("mcp:")}
    assert {call.tool for call in READ_CALLS} - measured_tools - unaddressed_tools == set()
    assert any(answer.surface == "rest" and answer.budget is not None for answer in report.answers)
