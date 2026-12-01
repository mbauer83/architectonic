"""R.8 — the response budgets hold when the model grows, and only a page grows with it.

The base fixture holds one of everything; the grown one adds four units of the content that made
answers grow in the evaluation that set the budgets (`tools.quality.fixture_growth`): a hub serving
forty components, data objects, decisions, and an FMEA analysis of twenty rows bound to the
components — and the selection shapes: each component serving the hub back, a viewpoint deriving a
relationship between every pair of components through it, and a diagram of the hub and half of them.
Every read the size report reaches is measured on both, over both MCP halves; the grown viewpoint's
execution and projection (~430 and ~570 KB) are what fails this gate at the 256 KB item budget, and
holds it under the override their rows state.

The backend refuses an answer over its budget, so an over-budget read reaches this gate as a failure
(`response_too_large`), not as a size.

* **Budgets hold** on both fixtures: no answer above its class budget, but for the reads the
  shrink-only register below names; and the base report reached every read the walks call.
* **An item or a catalog does not grow with the model**: from base to grown it may gain at most 2 KB.
  A page may grow up to its budget — that is what its cursor is for — and so may a read whose contract
  says it is sized by something other than the model (`ResponseContract.sized_by`).

Never an exact size: the fixtures are the suite's own content, and what is compared is growth.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from src.application.response_contract import ResponseContract
from src.infrastructure.mcp.read_tool_responses import tool_response
from src.infrastructure.rest.route_policy import BY_OPERATION
from tools.mcp.conformance import READ_CALLS
from tools.quality.fixture_backend import fixture_backend
from tools.quality.fixture_growth import grow_fixture_workspace
from tools.quality.response_size_report import MeasuredAnswer, ResponseSizeReport, measure

pytestmark = pytest.mark.slow_walk

#: Reads over their class budget today, each with the stage that answers it. Shrink-only.
OVER_BUDGET_YET: dict[str, str] = {
}

#: How much an `item` or `catalog` answer may gain when the model grows fourfold (R.8).
ITEM_GROWTH_ALLOWANCE = 2 * 1024


@pytest.fixture(scope="module")
def reports() -> Iterator[tuple[ResponseSizeReport, ResponseSizeReport]]:
    """The base and the grown fixture, measured one after the other: one fixture backend at a time.

    The suite's only live size measurement — each costs a fixture build and a walk of every read, so the
    report, the base budgets and the growth claims all read these two."""
    with fixture_backend() as base:
        measured_base = measure(base)
    with fixture_backend(grow=grow_fixture_workspace) as grown:
        measured_grown = measure(grown)
    yield measured_base, measured_grown


def _largest(report: ResponseSizeReport) -> dict[tuple[str, str], MeasuredAnswer]:
    """Each read's largest answer, where the report called it more than once."""
    largest: dict[tuple[str, str], MeasuredAnswer] = {}
    for answer in report.answers:
        key = (answer.surface, answer.operation)
        if answer.size is not None and (key not in largest or answer.size > (largest[key].size or 0)):
            largest[key] = answer
    return largest


def _contract(surface: str, operation: str) -> ResponseContract | None:
    return tool_response(operation) if surface == "mcp" else BY_OPERATION[operation].response_contract


def test_every_read_the_walks_reach_is_measured_against_its_budget(
    reports: tuple[ResponseSizeReport, ResponseSizeReport],
) -> None:
    """The base report reached everything: no read answered wrongly, no MCP read the conformance walk
    calls went unmeasured, and REST answers carried the size the backend states."""
    base, _grown = reports
    measured_tools = {answer.operation for answer in base.answers if answer.surface == "mcp"}
    unaddressed_tools = {gap.split("/")[1].split(":")[0] for gap in base.unaddressed if gap.startswith("mcp:")}

    assert base.failures == [], base.failures
    assert {call.tool for call in READ_CALLS} - measured_tools - unaddressed_tools == set()
    assert any(answer.surface == "rest" and answer.budget is not None for answer in base.answers)


def test_budgets_hold_on_the_fixture(reports: tuple[ResponseSizeReport, ResponseSizeReport]) -> None:
    """R.8 on the base fixture: no read answers above its class budget, counted over both MCP halves."""
    base, _grown = reports
    over = {answer.operation for answer in base.over_budget()} - set(OVER_BUDGET_YET)

    assert over == set(), base.table()


def test_budgets_hold_when_content_grows(reports: tuple[ResponseSizeReport, ResponseSizeReport]) -> None:
    _base, grown = reports
    over = {answer.operation for answer in grown.over_budget()} - set(OVER_BUDGET_YET)

    assert grown.failures == [], grown.failures
    assert over == set(), grown.table()


def test_an_item_or_catalog_answer_does_not_grow_with_the_model(
    reports: tuple[ResponseSizeReport, ResponseSizeReport],
) -> None:
    base, grown = _largest(reports[0]), _largest(reports[1])
    grew = {
        f"{surface} {operation}": f"{base[(surface, operation)].size} -> {answer.size} B"
        for (surface, operation), answer in grown.items()
        if answer.response_class in ("item", "catalog") and (surface, operation) in base
        and (contract := _contract(surface, operation)) is not None and contract.sized_by is None
        and (answer.size or 0) - (base[(surface, operation)].size or 0) > ITEM_GROWTH_ALLOWANCE
    }

    assert grew == {}, grew


def test_the_grown_fixture_grew(reports: tuple[ResponseSizeReport, ResponseSizeReport]) -> None:
    """The comparison means nothing if the growth did not arrive: the pages over it must be larger."""
    base, grown = _largest(reports[0]), _largest(reports[1])
    pages = [key for key, answer in grown.items() if answer.response_class == "page" and key in base]

    assert any((grown[key].size or 0) > (base[key].size or 0) for key in pages)
