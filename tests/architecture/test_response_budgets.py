"""Every read says how large its answer may be, and every read that grows with the model is a page.

The response contract (`src/application/response_contract.py`) is carried by the two registries that
already describe an operation: the `response` column of the REST route-policy row, and the MCP
read-tool row (`src/infrastructure/mcp/read_tool_responses.py`). Both refuse to load without it — a
GET row raises at import, a read-only tool at registration — so the static half of this gate asks the
other questions: that the declarations cover what is *served* and *registered*, that nothing declared
is stale, and that a `page` takes the two parameters a page is continued with.

The served OpenAPI document and the listed tools are the oracles, not the registries: they say what a
client can actually call.

`NOT_PAGED_YET_REST` and `NOT_PAGED_YET_MCP` are shrink-only. Each entry is a read that grows with
the model and has no cursor yet; stage 2 of the response-size work pages them, and the registers are
empty when it is done. A read may leave one; none may join it.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from src.application.response_contract import CLASS_BUDGETS, ResponseContract
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.mcp.read_tool_responses import READ_TOOL_RESPONSES
from src.infrastructure.rest.route_policy import BY_KEY, ROUTE_POLICY, STREAM, RouteRow

_PAGE_PARAMETERS = frozenset({"limit", "cursor"})

_UNPAGED = "grows with the model and answers all of it; stage 2 pages it"
_BY_OFFSET = "paged by limit and offset rather than the shared cursor; stage 2 moves it onto the cursor"
_LIMIT_ONLY = "bounded by a limit with no cursor to continue past it; stage 2 adds the cursor"
_IN_THE_BODY = "takes its limit in the request body and truncates; stage 2 decides its page"

#: Page-class reads that do not take `limit` and `cursor` yet, and why, by surface — an MCP tool and a
#: REST operation may share a name. Shrink-only.
NOT_PAGED_YET_REST: dict[str, str] = {
    "entities_list_entities": _BY_OFFSET,
    "documents_list_documents": _BY_OFFSET,
    "entities_search_artifacts": _LIMIT_ONLY,
    "entities_search_display_artifacts": _LIMIT_ONLY,
    "documents_search_reference_artifacts": _LIMIT_ONLY,
    "diagrams_discover_diagram_entities": _LIMIT_ONLY,
    "assurance_search_nodes": _LIMIT_ONLY,
    "assurance_scan_aibom_candidates": _LIMIT_ONLY,
    "access_list_decisions": _LIMIT_ONLY,
    "viewpoints_execute_viewpoint": _IN_THE_BODY,
    "connections_list_connections": _UNPAGED,
    "connections_list_connections_among": _UNPAGED,
    "diagrams_list_datatype_type_usages": _UNPAGED,
    "diagrams_list_diagrams": _UNPAGED,
    "diagrams_list_diagram_references": _UNPAGED,
    "diagrams_list_diagram_entities": _UNPAGED,
    "diagrams_list_diagram_connections": _UNPAGED,
    "changes_list_changes": _UNPAGED,
    "groups_list_groups": _UNPAGED,
    "candidates_list_candidates": _UNPAGED,
    "access_list_accounts": _UNPAGED,
    "access_list_all_tokens": _UNPAGED,
    "access_list_tokens": _UNPAGED,
    "candidates_check_candidates": _UNPAGED,
    "scratchpads_list_scratchpads": _UNPAGED,
    "icons_list_icons": _UNPAGED,
    "viewpoints_list_viewpoint_referencers": _UNPAGED,
    "assurance_list_nodes": _UNPAGED,
    "assurance_list_edges": _UNPAGED,
    "assurance_read_coverage": _UNPAGED,
    "assurance_verify_store": _UNPAGED,
    "assurance_read_risk_register": _UNPAGED,
    "assurance_list_baselines": _UNPAGED,
    "assurance_list_security_components": _UNPAGED,
    "assurance_list_security_findings": _UNPAGED,
    "assurance_list_vex_assessments": _UNPAGED,
    "assurance_list_analyses": _UNPAGED,
    "assurance_read_analysis_completeness": _UNPAGED,
    "assurance_read_gsn_draft": _UNPAGED,
    "assurance_list_gsn_publications": _UNPAGED,
    "assurance_list_groups": _UNPAGED,
    "assurance_list_participating_nodes": _UNPAGED,
    "assurance_list_diagrams": _UNPAGED,
}
NOT_PAGED_YET_MCP: dict[str, str] = {
    "artifact_query_search_artifacts": _LIMIT_ONLY,
    "artifact_query_list_artifacts": _UNPAGED,
    "artifact_query_find_connections_for": _UNPAGED,
    "artifact_query_icons": _UNPAGED,
    "artifact_verify": _UNPAGED,
    "scratchpad_list": _UNPAGED,
    "artifact_list_changes": _UNPAGED,
    "candidate_list": _UNPAGED,
    "assurance_list_bom_components": _UNPAGED,
    "assurance_list_vulnerabilities": _UNPAGED,
    "assurance_risk_register": _UNPAGED,
    "assurance_coverage": _UNPAGED,
    "assurance_draft_gsn": _UNPAGED,
    "assurance_case_completeness": _UNPAGED,
    "assurance_list_nodes": _UNPAGED,
    "assurance_list_edges": _UNPAGED,
    "assurance_verify": _UNPAGED,
    "assurance_stpa_complete": _UNPAGED,
    "assurance_cast_complete": _UNPAGED,
    "assurance_grc_complete": _UNPAGED,
    "assurance_list_analyses": _UNPAGED,
}


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    return _build_app().openapi()


def _served(document: dict[str, Any]) -> Iterator[tuple[RouteRow, dict[str, Any]]]:
    for path, operations in document.get("paths", {}).items():
        for method, operation in operations.items():
            row = BY_KEY.get((method.upper(), path))
            if row is not None:
                yield row, operation


def _reads(rows: tuple[RouteRow, ...]) -> list[RouteRow]:
    """Every row whose answer is a read: a GET, or a write-shaped operation that mutates nothing."""
    return [
        row for row in rows
        if row.response_kind != STREAM and (row.method == "GET" or row.mutation_domain == "none")
    ]


def _registered_tools() -> dict[str, Any]:
    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
    from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write

    return {
        tool.name: tool
        for server in (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
        for tool in server._tool_manager.list_tools()
    }


def _read_only(tool: Any) -> bool:
    return tool.annotations is not None and bool(tool.annotations.read_only_hint)


class TestEveryReadDeclaresAClass:
    def test_every_read_declares_a_class(self, document: dict[str, Any]) -> None:
        """R.7 — the REST half over what is served, the MCP half over what is registered."""
        undeclared_rest = sorted(
            row.operation_id for row, _operation in _served(document)
            if row in _reads(ROUTE_POLICY) and row.response is None
        )
        undeclared_mcp = sorted(
            name for name, tool in _registered_tools().items()
            if _read_only(tool) and name not in READ_TOOL_RESPONSES
        )

        assert undeclared_rest == [], f"declare `response=` on these route-policy rows: {undeclared_rest}"
        assert undeclared_mcp == [], f"declare these in read_tool_responses.py: {undeclared_mcp}"

    def test_every_read_tool_row_names_a_registered_read_tool(self) -> None:
        """A row for a tool that is gone, or that writes, is a declaration about nothing."""
        tools = _registered_tools()
        stale = sorted(name for name in READ_TOOL_RESPONSES if name not in tools or not _read_only(tools[name]))

        assert stale == [], stale

    def test_every_class_has_a_budget(self) -> None:
        assert set(CLASS_BUDGETS) == {"item", "page", "catalog", "export"}

    def test_every_override_carries_its_reason(self) -> None:
        """Construction refuses an override without one; this lists them, so they stay visible."""
        contracts: list[tuple[str, ResponseContract]] = [
            *((row.operation_id, row.response) for row in ROUTE_POLICY if row.response is not None),
            *READ_TOOL_RESPONSES.items(),
        ]
        overrides = {name: contract.override for name, contract in contracts if contract.override is not None}

        assert all(len(override.reason) >= 20 for override in overrides.values()), overrides


class TestEveryPageTakesALimitAndACursor:
    def _rest_pages_without(self, document: dict[str, Any]) -> set[str]:
        return {
            row.operation_id for row, operation in _served(document)
            if row.response is not None and row.response.response_class == "page"
            and not _PAGE_PARAMETERS <= {parameter["name"] for parameter in operation.get("parameters", [])}
        }

    def _mcp_pages_without(self) -> set[str]:
        return {
            name for name, tool in _registered_tools().items()
            if (contract := READ_TOOL_RESPONSES.get(name)) is not None and contract.response_class == "page"
            and not _PAGE_PARAMETERS <= set((tool.parameters or {}).get("properties") or {})
        }

    def test_every_page_class_read_takes_limit_and_cursor(self, document: dict[str, Any]) -> None:
        rest = self._rest_pages_without(document) - set(NOT_PAGED_YET_REST)
        mcp = self._mcp_pages_without() - set(NOT_PAGED_YET_MCP)

        assert (sorted(rest), sorted(mcp)) == ([], []), (
            f"a page-class read must take `limit` and `cursor` (domain.paging): REST {sorted(rest)}, MCP {sorted(mcp)}"
        )

    def test_the_register_holds_only_what_is_still_unpaged(self, document: dict[str, Any]) -> None:
        """Shrink-only: an entry whose read now takes both parameters has to leave."""
        rest = set(NOT_PAGED_YET_REST) - self._rest_pages_without(document)
        mcp = set(NOT_PAGED_YET_MCP) - self._mcp_pages_without()

        assert (sorted(rest), sorted(mcp)) == ([], []), f"paged now; remove from the register: {rest | mcp}"
