"""Every page-class read walks: its cursor visits each item once, and its rows name rather than describe.

R.9 and R.12 of the response contract, against the fixture backend — the product as served, over both
surfaces, so the walk covers the routes and tools as a client meets them rather than the use cases
behind them. The pairing of a cursor with its reader is held in `tests/domain/test_paging.py`, over
what a cursor permits and across a write between two pages; this is the claim that every page read
actually hands its cursor back.

* **Pages walk.** Each read is asked for one item at a time and followed to its last page. No item
  comes twice, and where the order is the collection's own the walk sees `total` items. A ranking's
  `total` counts what was ranked so far, so a ranked read is held to the first claim only.
* **Rows name, not describe** (MCP). No answer states a null; no list row carries an absolute path.

The fixture is the suite's own content, so the counts are the walk's own to compare, never asserted
as numbers.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import anyio
import pytest

from src.infrastructure.mcp.read_tool_responses import READ_TOOL_RESPONSES
from src.infrastructure.rest.route_policy import BY_OPERATION
from tests.architecture.test_response_budgets import NOT_PAGED_YET_MCP, NOT_PAGED_YET_REST
from tools.quality.fixture_backend import FixtureBackend, fixture_backend

#: Reads cut by rank rather than by a key of the collection: `total` counts what was ranked so far.
RANKINGS = frozenset({
    "entities_search_artifacts", "entities_search_display_artifacts", "documents_search_reference_artifacts",
    "diagrams_discover_diagram_entities", "assurance_search_nodes", "assurance_scan_aibom_candidates",
    "artifact_query_search_artifacts",
})
#: 422: the route needs a query parameter this walk has no value for; 409: the route is not served by
#: this deployment (the access lists on a backend without accounts). Not addressed, as the
#: response-size report counts them, rather than broken.
_NOT_ADDRESSED = frozenset({422, 409})
#: Pages whose items travel under another name, each with why. The datatype catalogue answers
#: `classifiers` beside `primitives` and states no total (a catalogue shape the palette reads); the
#: FMEA matrix answers `rows` (its stage-P shape). Both continue by `next_cursor` like every page.
ITEMS_UNDER: dict[str, str] = {
    "diagrams_list_datatype_types": "classifiers",
    "artifact_query_datatype_types": "classifiers",
    "assurance_fmea_matrix": "rows",
}
#: A walk that has not ended after this many single-item pages is a cursor that does not advance.
PAGE_LIMIT = 400


@pytest.fixture(scope="module")
def backend() -> Iterator[FixtureBackend]:
    with fixture_backend() as running:
        yield running


def _with_page(path: str, cursor: str | None) -> str:
    parts = urlsplit(path)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in ("limit", "cursor")]
    query.append(("limit", "1"))
    if cursor is not None:
        query.append(("cursor", cursor))
    return urlunsplit(parts._replace(query=urlencode(query)))


def _get(backend: FixtureBackend, path: str) -> Any:
    with urllib.request.urlopen(f"{backend.base_url}{path}", timeout=60) as response:  # noqa: S310
        return json.loads(response.read())


def _items_of(read: str, page: Mapping[str, Any]) -> list[Any]:
    return list(page.get(ITEMS_UNDER.get(read, "items")) or [])


def _walk(read: str, fetch: Any) -> tuple[list[str], int | None]:
    """Every item of a page read, one page at a time, and the `total` the first page stated.

    Every page states `next_cursor`, null on the last: the envelope's contract on every route,
    including one whose rows omit their nulls."""
    seen: list[str] = []
    cursor: str | None = None
    total: int | None = None
    for _ in range(PAGE_LIMIT):
        page = fetch(cursor)
        assert "next_cursor" in page, "a page did not state its next_cursor"
        total = page.get("total") if total is None else total
        seen.extend(json.dumps(item, sort_keys=True) for item in _items_of(read, page))
        cursor = page.get("next_cursor")
        if cursor is None:
            return seen, total
    raise AssertionError(f"the cursor did not reach the end in {PAGE_LIMIT} pages")


def _rest_pages(backend: FixtureBackend) -> list[tuple[str, str]]:
    from tools.quality.response_size_report import _rest_paths

    return [
        (operation, path) for operation, path in _rest_paths(backend)
        if (contract := BY_OPERATION[operation].response_contract) is not None and contract.response_class == "page"
        and operation not in NOT_PAGED_YET_REST
    ]


def test_every_rest_page_walks_each_item_once(backend: FixtureBackend) -> None:
    pages = _rest_pages(backend)
    problems: list[str] = []
    for operation, path in pages:
        try:
            seen, total = _walk(operation, lambda cursor, path=path: _get(backend, _with_page(path, cursor)))
        except urllib.error.HTTPError as failed:
            with failed:
                if failed.code not in _NOT_ADDRESSED:
                    problems.append(f"{operation}: {failed}")
            continue
        except AssertionError as failed:
            problems.append(f"{operation}: {failed}")
            continue
        if len(seen) != len(set(seen)):
            problems.append(f"{operation}: an item came twice")
        if operation not in RANKINGS and total is not None and total != len(seen):
            problems.append(f"{operation}: walked {len(seen)} items of a stated total of {total}")

    assert pages, "no page-class route was addressable — the walk asserts nothing"
    assert problems == [], problems


# ── MCP ───────────────────────────────────────────────────────────────────────


def _nulls_in(value: object, where: str = "") -> list[str]:
    if isinstance(value, Mapping):
        return [
            found for key, member in value.items()
            for found in (
                [f"{where}.{key}"] if member is None and key != "next_cursor" else _nulls_in(member, f"{where}.{key}")
            )
        ]
    if isinstance(value, list):
        return [found for index, member in enumerate(value) for found in _nulls_in(member, f"{where}[{index}]")]
    return []


def _absolute_paths_in(rows: list[Any]) -> list[str]:
    home = os.path.expanduser("~")
    return [
        f"{key}={value}" for row in rows if isinstance(row, Mapping) for key, value in row.items()
        if isinstance(value, str) and (value.startswith(home) or (key == "path" and value.startswith("/")))
    ]


async def _mcp_answers(url: str) -> dict[str, list[dict[str, Any]]]:
    """Every page of every page-class read tool the conformance walk calls, one item at a time."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from tools.mcp import conformance

    calls = {call.tool: call for call in conformance.READ_CALLS}
    answers: dict[str, list[dict[str, Any]]] = {}
    seed = None
    for mount in conformance.READ_MOUNTS:
        async with streamable_http_client(f"{url}/mcp/{mount}") as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                seed = await (
                    conformance._discover_seed(session) if seed is None  # noqa: SLF001
                    else conformance._discover_assurance_seed(session, seed)  # noqa: SLF001
                )
                for tool in (await session.list_tools()).tools:
                    call = calls.get(tool.name)
                    contract = READ_TOOL_RESPONSES.get(tool.name)
                    if (
                        call is None or contract is None or contract.response_class != "page"
                        or tool.name in NOT_PAGED_YET_MCP
                    ):
                        continue
                    if any(getattr(seed, need) is None for need in call.needs):
                        continue
                    pages: list[dict[str, Any]] = []
                    cursor: str | None = None
                    for _ in range(PAGE_LIMIT):
                        arguments = {**call.arguments(seed), "limit": 1, **({"cursor": cursor} if cursor else {})}
                        result = await session.call_tool(tool.name, arguments)
                        # The structured half where the tool declares one; the YAML text where it does not.
                        decoded = result.structured_content or conformance._decoded(  # noqa: SLF001
                            conformance._text_of(result),  # noqa: SLF001
                        )
                        page = decoded if isinstance(decoded, dict) else {}
                        pages.append(page)
                        cursor = page.get("next_cursor")
                        if cursor is None or result.is_error:
                            break
                    answers[tool.name] = pages
    return answers


@pytest.fixture(scope="module")
def mcp_pages(backend: FixtureBackend) -> dict[str, list[dict[str, Any]]]:
    answers: dict[str, list[dict[str, Any]]] = {}

    async def walk() -> None:
        answers.update(await _mcp_answers(backend.base_url))

    anyio.run(walk)
    return answers


def test_every_mcp_page_walks_each_item_once(mcp_pages: dict[str, list[dict[str, Any]]]) -> None:
    problems: list[str] = []
    for tool, pages in mcp_pages.items():
        seen = [json.dumps(item, sort_keys=True) for page in pages for item in _items_of(tool, page)]
        if len(seen) != len(set(seen)):
            problems.append(f"{tool}: an item came twice")
        if pages and pages[-1].get("next_cursor") is not None:
            problems.append(f"{tool}: the walk stopped before the last page")
        stated = pages[0].get("total") if pages else None
        if tool not in RANKINGS and stated is not None and stated != len(seen):
            problems.append(f"{tool}: walked {len(seen)} items of a stated total of {stated}")

    assert mcp_pages, "no page-class tool was walked — the walk asserts nothing"
    assert problems == [], problems


def test_rows_name_not_describe(mcp_pages: dict[str, list[dict[str, Any]]]) -> None:
    """R.12 — an MCP answer states no null, and no list row carries an absolute path."""
    nulls = {tool: found for tool, pages in mcp_pages.items() if (found := _nulls_in(pages))}
    paths = {
        tool: found for tool, pages in mcp_pages.items()
        if (found := _absolute_paths_in([item for page in pages for item in _items_of(tool, page)]))
    }

    assert nulls == {}, nulls
    assert paths == {}, paths


async def _projected_first_pages(url: str, keys: dict[str, str]) -> dict[str, dict[str, Any]]:
    """The first page of each tool in `keys`, asked for that one key of each row."""
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from tools.mcp import conformance

    calls = {call.tool: call for call in conformance.READ_CALLS}
    answers: dict[str, dict[str, Any]] = {}
    seed = None
    for mount in conformance.READ_MOUNTS:
        async with streamable_http_client(f"{url}/mcp/{mount}") as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                seed = await (
                    conformance._discover_seed(session) if seed is None  # noqa: SLF001
                    else conformance._discover_assurance_seed(session, seed)  # noqa: SLF001
                )
                for tool in (await session.list_tools()).tools:
                    if tool.name not in keys:
                        continue
                    arguments = {**calls[tool.name].arguments(seed), "limit": 2, "fields": [keys[tool.name]]}
                    result = await session.call_tool(tool.name, arguments)
                    decoded = result.structured_content or conformance._decoded(  # noqa: SLF001
                        conformance._text_of(result),  # noqa: SLF001
                    )
                    answers[tool.name] = decoded if isinstance(decoded, dict) else {}
    return answers


def test_every_mcp_page_answers_only_the_fields_asked_for(
    backend: FixtureBackend, mcp_pages: dict[str, list[dict[str, Any]]],
) -> None:
    """A9 — `fields=` on every page-class tool, through the tool as a client calls it."""
    keys = {
        tool: next(iter(row))
        for tool, pages in mcp_pages.items()
        if pages and (rows := _items_of(tool, pages[0])) and isinstance(row := rows[0], Mapping) and row
    }
    answers: dict[str, dict[str, Any]] = {}

    async def walk() -> None:
        answers.update(await _projected_first_pages(backend.base_url, keys))

    anyio.run(walk)
    wider = {
        tool: sorted(extra)
        for tool, page in answers.items()
        if (extra := {key for row in _items_of(tool, page) if isinstance(row, Mapping) for key in row} - {keys[tool]})
    }

    # A tool that refused the argument answered a sentence, not a page: no rows at all.
    unanswered = sorted(tool for tool, page in answers.items() if not _items_of(tool, page))

    assert keys, "no page-class tool had a row to project — the check asserts nothing"
    assert set(answers) == set(keys), sorted(set(keys) - set(answers))
    assert unanswered == [], unanswered
    assert wider == {}, wider


def test_the_mcp_read_walk_asks_every_answer_whether_it_names_a_place_on_the_server(
    backend: FixtureBackend, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The question the write walk and both REST walks ask (`tools/quality/local_paths_in_answers`), asked
    by the read walk as well: of every tool it calls, and a finding fails the walk under the mount's name."""
    from tools.mcp import conformance

    asked: list[str] = []

    def finding(operation: str, answer: str, roots: tuple[str, ...]) -> str | None:
        asked.append(operation)
        assert answer.strip() and roots
        return f"{operation}: names a place" if operation == "artifact_query_stats" else None

    monkeypatch.setattr(conformance.local_paths_in_answers, "finding", finding)
    report = conformance.Report()

    anyio.run(conformance.walk_reads, backend.base_url, report)

    assert "read/artifact_query_stats: names a place" in report.failures
    assert report.called > 1 and len(asked) >= report.called - len(report.failures)


def test_no_mcp_read_names_a_place_on_the_serving_machine(backend: FixtureBackend) -> None:
    from tools.mcp import conformance

    report = conformance.Report()

    anyio.run(conformance.walk_reads, backend.base_url, report)

    assert [said for said in report.failures if "names a place on the serving machine" in said] == []
