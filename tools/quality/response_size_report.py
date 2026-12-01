"""Measure what every read answers on the fixture backend, against the budget it declares, as a table.

The dynamic half of the response-budget gate. The backend refuses an answer over its budget
(`response_too_large`), so an over-budget read arrives here as a failure naming it; the table ranks the
rest by how close each is to its budget.

What it measures, and how:

* **MCP** — every read-mount tool the conformance walk calls (`tools/mcp/conformance.py`), sized as the
  server sizes it: the serialised tool result, both halves, against the tool's read-tool row.
* **REST** — every GET whose template takes no parameter, plus the reads the REST read walk addresses
  (`tools/quality/rest_read_walk.py`), plus the reads of the grown fixture's selection shapes — a
  viewpoint's execution and projection, a diagram's context (`fixture_growth`) — sized by the
  `X-Response-Bytes` the backend answers, against the route-policy row. An answer without the header
  is reported: a budgeted success always carries it.

Exact sizes are never asserted. The fixture is the suite's own content, and how large an answer is
depends on it; what the table is for is ranking — which reads are close to their budget, and which are
over it.

Usage:

    uv run tools/quality/response_size_report.py --out /tmp/response-sizes.md
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.quality.fixture_backend import FixtureBackend, fixture_backend  # noqa: E402

_RESPONSE_BYTES = "x-response-bytes"


@dataclass(frozen=True)
class MeasuredAnswer:
    """One answer, its size as sent, and what its operation allows."""

    surface: str
    operation: str
    response_class: str
    size: int | None
    budget: int | None
    #: Why there is no size, where there is none.
    note: str = ""

    @property
    def share(self) -> float:
        """The fraction of its budget the answer took; zero where either is unknown."""
        return self.size / self.budget if self.size is not None and self.budget else 0.0


@dataclass
class ResponseSizeReport:
    answers: list[MeasuredAnswer]
    #: Reads this report could not address: a tool whose seed the fixture lacks, a route that requires
    #: a query parameter it has no value for. Listed, because a gap reported as a pass is no report.
    unaddressed: list[str]
    #: Answers that were reached and are wrong: an error status, or a size the header misstates.
    failures: list[str]

    def over_budget(self) -> list[MeasuredAnswer]:
        return [answer for answer in self.answers if answer.share > 1.0]

    def table(self) -> str:
        """Every answer, the closest to its budget first."""
        lines = [
            "| Surface | Operation | Class | Bytes | Budget | Share |",
            "| --- | --- | --- | ---: | ---: | ---: |",
        ]
        for answer in sorted(self.answers, key=lambda a: (-a.share, a.surface, a.operation)):
            size = "—" if answer.size is None else f"{answer.size:,}"
            budget = "—" if answer.budget is None else f"{answer.budget:,}"
            share = f"{answer.share:.0%}" if answer.share else (answer.note or "—")
            lines.append(
                f"| {answer.surface} | {answer.operation} | {answer.response_class} | {size} | {budget} | {share} |"
            )
        return "\n".join(lines) + "\n"


def _mcp_answers(backend: FixtureBackend) -> tuple[list[MeasuredAnswer], list[str]]:
    import anyio

    from src.infrastructure.mcp.read_tool_responses import tool_response
    from tools.mcp import conformance

    answers: list[MeasuredAnswer] = []

    def observe(_mount: str, tool: str, result: Any) -> None:
        contract = tool_response(tool)
        sent = len(result.model_dump_json(by_alias=True, exclude_none=True).encode())
        answers.append(MeasuredAnswer("mcp", tool, contract.response_class, sent, contract.budget_on("mcp")))

    walked = conformance.Report()

    async def walk() -> None:
        await conformance.walk_reads(backend.base_url, walked, observe=observe)

    anyio.run(walk)
    return answers, [f"mcp: {failure}" for failure in walked.failures]


#: The status a route answers when a required query parameter is missing: not addressed, not broken.
_REQUIRES_A_QUERY = 422
#: The refusal code of a route this deployment does not serve (an access route on a backend without accounts):
#: not addressed, not broken.
_NOT_SERVED_HERE = "not_configured"
#: The refusal of an answer over its budget: reached, and wrong.
_TOO_LARGE = "response_too_large"


def _rest_paths(backend: FixtureBackend) -> list[tuple[str, str]]:
    """(operation, path) for every GET this report can address without inventing an identifier."""
    from src.infrastructure.rest.route_policy import ROUTE_POLICY, path_parameters
    from tools.quality.rest_read_walk import READ_STEPS

    parameterless = [
        (row.operation_id, row.template) for row in ROUTE_POLICY
        if row.method == "GET" and not path_parameters(row.template) and row.response_contract is not None
    ]
    covered = {operation for operation, _path in parameterless}
    addressed = []
    for step in READ_STEPS:
        if step.operation_id in covered:
            continue
        try:
            addressed.append((step.operation_id, step.path(backend)))
        except LookupError:
            continue
    return parameterless + addressed


def _get_json(backend: FixtureBackend, path: str) -> Any:
    with urllib.request.urlopen(f"{backend.base_url}{path}", timeout=90) as response:  # noqa: S310
        return json.loads(response.read())


def _grown_reads(backend: FixtureBackend) -> list[tuple[str, str, dict[str, object] | None]]:
    """(operation, path, POST body) for the reads of the grown selection shapes, where the fixture has them."""
    from tools.quality.fixture_growth import GROWN_DIAGRAM_NAME, GROWN_VIEWPOINT_SLUG

    reads: list[tuple[str, str, dict[str, object] | None]] = []
    selects: dict[str, object] = {"slug": GROWN_VIEWPOINT_SLUG}
    if any(entry.get("slug") == GROWN_VIEWPOINT_SLUG for entry in _get_json(backend, "/api/viewpoints")["viewpoints"]):
        reads += [
            ("viewpoints_execute_viewpoint", "/api/viewpoints/execute", selects),
            ("viewpoints_execute_viewpoint_projection", "/api/viewpoints/execute-projection", selects),
        ]
    query = urllib.parse.urlencode({"limit": 200})
    diagrams = _get_json(backend, f"/api/diagrams?{query}")["items"]
    grown = [row for row in diagrams if row.get("name") == GROWN_DIAGRAM_NAME]
    for row in grown:
        reads.append((
            "diagrams_read_diagram_context",
            f"/api/diagrams/{urllib.parse.quote(str(row['artifact_id']), safe='')}/context", None,
        ))
    return reads


def _rest_answer(
    backend: FixtureBackend, operation: str, path: str, body: dict[str, object] | None = None,
) -> MeasuredAnswer | str:
    from src.infrastructure.rest.route_policy import BY_OPERATION

    contract = BY_OPERATION[operation].response_contract
    if contract is None:
        return f"rest: {operation}: a stream, which has no one answer to measure"
    budget = contract.budget_on("rest")
    method = "GET" if body is None else "POST"
    request = urllib.request.Request(  # noqa: S310
        f"{backend.base_url}{path}", method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={} if body is None else {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
            answered = response.read()
            stated = response.headers.get(_RESPONSE_BYTES)
    except urllib.error.HTTPError as error:
        with error:
            refusal = _refusal_code(error.read())
        if refusal == _TOO_LARGE:
            return f"rest: {operation}: {method} {path} -> {error.code} {_TOO_LARGE}"
        if error.code == _REQUIRES_A_QUERY:
            return f"rest: {operation}: {method} {path} -> {error.code} (requires a query parameter)"
        if refusal == _NOT_SERVED_HERE:
            return f"rest: {operation}: {method} {path} -> {error.code} (not served by this deployment)"
        return f"rest: {operation}: {method} {path} -> {error.code}"
    if budget is None:
        return MeasuredAnswer("rest", operation, contract.response_class, len(answered), None, "unbudgeted")
    if stated is None or int(stated) != len(answered):
        return f"rest: {operation}: {method} {path} answered {len(answered)} bytes with X-Response-Bytes {stated!r}"
    return MeasuredAnswer("rest", operation, contract.response_class, len(answered), budget)


def _refusal_code(body: bytes) -> str | None:
    """The machine-readable code of a REST refusal (`{"detail": {"code": …}}`), where it has one."""
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return None
    return detail.get("code") if isinstance(detail, dict) else None


def measure(backend: FixtureBackend) -> ResponseSizeReport:
    """Every read this report can reach on `backend`, measured."""
    answers, mcp_gaps = _mcp_answers(backend)
    unaddressed = [gap for gap in mcp_gaps if "SEED absent" in gap]
    failures = [gap for gap in mcp_gaps if "SEED absent" not in gap]
    reads = [(operation, path, None) for operation, path in _rest_paths(backend)] + _grown_reads(backend)
    for operation, path, body in reads:
        outcome = _rest_answer(backend, operation, path, body)
        if isinstance(outcome, MeasuredAnswer):
            answers.append(outcome)
        elif outcome.endswith(("(requires a query parameter)", "(not served by this deployment)")):
            unaddressed.append(outcome)
        else:
            failures.append(outcome)
    return ResponseSizeReport(answers, unaddressed, failures)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="where to write the table (Markdown)")
    args = parser.parse_args(argv)

    with fixture_backend() as backend:
        report = measure(backend)
    args.out.write_text(report.table(), encoding="utf-8")
    print(f"{len(report.answers)} answers measured, {len(report.over_budget())} over budget; table: {args.out}")
    for gap in report.unaddressed:
        print(f"  not addressed: {gap}")
    for failure in report.failures:
        print(f"  FAILED: {failure}")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
