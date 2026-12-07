"""The enforcement point: every REST route and every MCP tool is decided for the request's principal
(acceptance 1.4, 1.4c, 1.10, 3.5; C1, C11, SC01, SC19, SC28).

Old behaviour: no route and no tool asked who was calling; unlock and credential supply trusted a loopback
address and a header.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp_types import ListToolsResult, Tool
from starlette.requests import Request

from src.application.identity.tokens import mint_token
from src.application.operations import CATALOG
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_artifact_server, mcp_assurance_server
from src.infrastructure.mcp.operation_server import ACCESS_REFUSED, enforce_tool_access
from src.infrastructure.rest.contracts.operator_request import operator_request_headers
from src.infrastructure.rest.enforcement import enforce_operation
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account, cleared

_EVERYTHING_A_TOKEN_CAN_HOLD = TokenScope(
    engagements=frozenset({ENGAGEMENT}), write=True, assurance=True, destructive=True,
)
_ADMINISTER_ROWS = [row for row in ROUTE_POLICY if row.operation.action == "administer"]
_SERVERS = {
    "read": mcp_artifact_server.mcp_read,
    "write": mcp_artifact_server.mcp_write,
    "assurance-read": mcp_assurance_server.mcp_assurance_read,
    "assurance-write": mcp_assurance_server.mcp_assurance_write,
}


def _token(
    served: ServedAccounts, login: str, scope: TokenScope, *, administrator: bool = False, assurance: bool = False,
) -> dict[str, str]:
    holder = account(served.identity, login, administrator=administrator)
    if assurance:
        cleared(served.identity, holder, writes=True)
    minted = mint_token(served.identity, holder.id, name="agent", scope=scope, now=NOW)
    return {"Authorization": f"Bearer {minted.text}"}


def _address(template: str) -> str:
    return re.sub(r"\{[^}]+\}", "x", template)


def _reason(response: Any) -> str:
    assert response.status_code == 403, (response.status_code, response.text)
    return str(response.json()["detail"]["details"]["reason_code"])


def _decided_and_let_through(response: Any) -> bool:
    """Whether the request got past authentication and the decision: whatever the handler then said."""
    if response.status_code == 401:
        return False
    if response.status_code != 403:
        return True
    return response.json()["detail"]["details"]["reason_code"] not in {
        "token_never_administers", "token_scope", "token_engagement", "token_space", "token_assurance",
        "token_destructive",
        "not_permitted", "no_clearance", "policy_error",
    }


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
class TestATokenOverRest:
    def test_a_token_reads(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT})))

        assert served.client().get("/api/modules", headers=token).status_code == 200

    def test_a_token_that_states_only_its_engagement_does_not_write(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT})))

        refused = served.client().post("/api/entities", json={}, headers=token)

        assert _reason(refused) == "token_scope"

    def test_a_token_given_write_passes_the_decision_and_needs_no_page_headers(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}), write=True))

        assert _decided_and_let_through(served.client().post("/api/entities", json={}, headers=token))

    def test_a_token_for_another_engagement_is_refused_on_this_ones_address(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({"ENG-B"}), write=True))

        assert _reason(served.client().get("/api/modules", headers=token)) == "token_engagement"
        assert _reason(served.client().post("/api/entities", json={}, headers=token)) == "token_engagement"

    @pytest.mark.parametrize("row", _ADMINISTER_ROWS, ids=lambda row: row.operation_id)
    def test_no_administration_operation_is_reachable_by_a_token(self, tmp_path: Path, row: Any) -> None:
        """A walk over the route policy: the widest token there can be, held by a system administrator."""
        served = serving_accounts(tmp_path)
        token = _token(served, "owner", _EVERYTHING_A_TOKEN_CAN_HOLD, administrator=True)

        refused = served.client().request(row.method, _address(row.template), json={}, headers=token)

        assert _reason(refused) == "token_never_administers"

    def test_the_walk_covers_the_operations_that_were_behind_the_operator_gate(self) -> None:
        assert {"sync_supply_credentials", "assurance_reload_store"} <= {row.operation_id for row in _ADMINISTER_ROWS}

    def test_a_token_without_the_assurance_opt_in_does_not_reach_the_assurance_store(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}), write=True))

        assert _reason(served.client().get("/api/assurance/analyses", headers=token)) == "token_assurance"

    def test_an_assurance_delete_needs_the_destructive_opt_in(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        # Held by cleared assurance writers: nothing else reaches the store.
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True, assurance=True)
        without = _token(served, "ada", scope, assurance=True)
        with_it = _token(served, "grace", _EVERYTHING_A_TOKEN_CAN_HOLD, assurance=True)
        client = served.client()

        refused = client.delete("/api/assurance/nodes/HAZ@1.x", headers=without)
        decided = client.delete("/api/assurance/nodes/HAZ@1.x", headers=with_it)

        assert _reason(refused) == "token_destructive"
        assert _decided_and_let_through(decided)

    def test_deleting_engagement_content_needs_no_opt_in_because_it_is_versioned(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        token = _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}), write=True))

        assert _decided_and_let_through(served.client().delete("/api/entities/APP@1.x", headers=token))

    def test_every_irreversible_operation_is_an_assurance_write(self) -> None:
        irreversible = [operation for operation in CATALOG.by_id.values() if operation.irreversible]

        assert {"assurance_delete_node", "assurance_delete_analysis"} <= {op.operation_id for op in irreversible}
        assert all(op.action == "write" and op.operation_id.startswith("assurance_") for op in irreversible)


class TestASession:
    def test_an_account_reads_and_writes_and_does_not_administer(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")

        assert browser.get("/api/modules").status_code == 200
        assert _decided_and_let_through(browser.post("/api/entities", json={}, headers=served.page_headers))
        assert _reason(browser.post("/api/viewpoints", json={}, headers=served.page_headers)) == "not_permitted"

    @pytest.mark.parametrize("row", _ADMINISTER_ROWS, ids=lambda row: row.operation_id)
    def test_a_system_administrators_session_reaches_every_administration_operation(
        self, tmp_path: Path, row: Any,
    ) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "owner", administrator=True)
        browser = served.client()
        served.log_in(browser, "owner")

        response = browser.request(row.method, _address(row.template), json={}, headers=served.page_headers)

        assert _decided_and_let_through(response), (response.status_code, response.text)


@pytest.mark.verifies("REQ@1796315253.gTbxSyo")
class TestNothingIsPrivilegedByClientAddress:
    """Acceptance 1.10: where accounts are served, the loopback operator gate decides nothing."""

    _GATED = [row for row in ROUTE_POLICY if row.gate == "local_operator"]

    @pytest.mark.parametrize("row", _GATED, ids=lambda row: row.operation_id)
    def test_a_loopback_request_with_the_operator_header_and_no_session_is_refused(
        self, tmp_path: Path, row: Any,
    ) -> None:
        served = serving_accounts(tmp_path)
        loopback = served.client(address="127.0.0.1")

        refused = loopback.request(
            row.method, _address(row.template), json={}, headers={**served.page_headers, **operator_request_headers()},
        )

        assert refused.status_code == 401

    @pytest.mark.parametrize("row", _GATED, ids=lambda row: row.operation_id)
    def test_with_a_session_that_does_not_own_the_deployment_it_is_refused_too(self, tmp_path: Path, row: Any) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        loopback = served.client(address="127.0.0.1")
        served.log_in(loopback, "ada")

        refused = loopback.request(
            row.method, _address(row.template), json={}, headers={**served.page_headers, **operator_request_headers()},
        )

        assert _reason(refused) == "not_permitted"

    @pytest.mark.parametrize("row", _GATED, ids=lambda row: row.operation_id)
    def test_an_owners_session_from_anywhere_needs_no_operator_header(self, tmp_path: Path, row: Any) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "owner", administrator=True)
        elsewhere = served.client(address="10.20.1.5")
        served.log_in(elsewhere, "owner")

        response = elsewhere.request(row.method, _address(row.template), json={}, headers=served.page_headers)

        assert response.status_code != 401
        assert not (response.status_code == 403 and "operator_request_required" in response.text)


@pytest.mark.verifies("REQ@1796315253.Dpts26c")
class TestEveryRouteRunsBehindTheDecision:
    def test_the_dependency_is_on_every_api_route_of_the_application(self, tmp_path: Path) -> None:
        """Read from the served routes, where the application's dependencies are resolved per route."""
        served = serving_accounts(tmp_path)
        served_routes = [
            context for context in iter_route_contexts(served.app.routes)
            if isinstance(context.original_route, APIRoute) and context.path is not None
        ]
        api = [context for context in served_routes if context.path.startswith(("/api/", "/admin/api/"))]

        unguarded = [
            context.path for context in api
            if enforce_operation not in {dependency.call for dependency in context.dependant.dependencies}
        ]

        assert len(api) > 100
        assert unguarded == []


def _context(served: ServedAccounts, method: str, principal: Any, params: dict[str, Any] | None = None) -> Any:
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    return ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method=method, params=params, request_id=1, request=request,
    )


def _principal_of(served: ServedAccounts, headers: dict[str, str]) -> Any:
    from src.application.identity.tokens import principal_of_token

    text = headers["Authorization"].removeprefix("Bearer ")
    return principal_of_token(served.identity, text, source=None, now=NOW)


def _listing(served: ServedAccounts, mount: str, principal: Any) -> set[str]:
    server = _SERVERS[mount]

    async def everything(_ctx: Any) -> dict[str, Any]:
        """As the SDK's chain hands it to a middleware: already in wire form."""
        listing = ListToolsResult(tools=await server.list_tools())
        return listing.model_dump(by_alias=True, mode="json", exclude_none=True)

    listed = asyncio.run(enforce_tool_access(_context(served, "tools/list", principal), everything))
    assert isinstance(listed, dict)
    return {tool["name"] for tool in listed["tools"]}


class TestAnMcpTool:
    @pytest.mark.parametrize("mount", sorted(_SERVERS))
    @pytest.mark.verifies("REQ@1796315253.Dpts26c")
    def test_every_mount_runs_the_decision(self, mount: str) -> None:
        assert enforce_tool_access in _SERVERS[mount].middleware

    @pytest.mark.parametrize("mount", sorted(_SERVERS))
    def test_a_token_is_listed_no_administration_tool(self, tmp_path: Path, mount: str) -> None:
        served = serving_accounts(tmp_path)
        principal = _principal_of(served, _token(served, "owner", _EVERYTHING_A_TOKEN_CAN_HOLD, administrator=True))

        listed = _listing(served, mount, principal)

        assert not {name for name in listed if CATALOG.by_tool[name].action == "administer"}
        assert listed, "what the token may call is still listed"

    def test_a_listing_handed_over_as_a_model_is_filtered_too(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        principal = _principal_of(served, _token(served, "owner", _EVERYTHING_A_TOKEN_CAN_HOLD, administrator=True))

        async def everything(_ctx: Any) -> ListToolsResult:
            return ListToolsResult(tools=await _SERVERS["write"].list_tools())

        listed = asyncio.run(enforce_tool_access(_context(served, "tools/list", principal), everything))

        assert isinstance(listed, dict)
        assert "artifact_viewpoint" not in {tool["name"] for tool in listed["tools"]}

    def test_the_tools_that_administer_exist_so_the_filter_has_something_to_remove(self) -> None:
        tools: list[Tool] = asyncio.run(_SERVERS["write"].list_tools())

        assert {"artifact_viewpoint", "artifact_admin_reindex"} <= {
            tool.name for tool in tools if CATALOG.by_tool[tool.name].action == "administer"
        }

    def test_a_read_only_token_is_listed_no_write_tool(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        principal = _principal_of(served, _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}))))

        listed = _listing(served, "write", principal)

        assert listed and all(CATALOG.by_tool[name].action == "read" for name in listed)

    def test_a_token_without_the_assurance_opt_in_is_listed_no_assurance_tool(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        principal = _principal_of(
            served, _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)),
        )

        assert _listing(served, "assurance-read", principal) == set()

    @pytest.mark.parametrize(
        ("tool", "scope", "reason"),
        [
            ("artifact_viewpoint", _EVERYTHING_A_TOKEN_CAN_HOLD, "token_never_administers"),
            ("artifact_admin_reindex", _EVERYTHING_A_TOKEN_CAN_HOLD, "token_never_administers"),
            ("artifact_create_entity", TokenScope(engagements=frozenset({ENGAGEMENT})), "token_scope"),
            ("artifact_query_stats", TokenScope(engagements=frozenset({"ENG-B"})), "token_engagement"),
            (
                "assurance_delete_node",
                TokenScope(engagements=frozenset({ENGAGEMENT}), write=True, assurance=True),
                "token_destructive",
            ),
        ],
    )
    def test_a_call_the_token_may_not_make_is_refused_before_the_tool_runs(
        self, tmp_path: Path, tool: str, scope: TokenScope, reason: str,
    ) -> None:
        served = serving_accounts(tmp_path)
        principal = _principal_of(served, _token(served, "owner", scope, administrator=True))
        ran: list[str] = []

        async def the_tool(_ctx: Any) -> None:
            ran.append(tool)

        context = _context(served, "tools/call", principal, {"name": tool, "arguments": {"node_id": "HAZ@1.x"}})
        with pytest.raises(MCPError) as refusal:
            asyncio.run(enforce_tool_access(context, the_tool))

        assert refusal.value.code == ACCESS_REFUSED
        assert refusal.value.data == {"code": "forbidden", "reason_code": reason}
        assert ran == []

    def test_a_permitted_call_runs_as_its_principal(self, tmp_path: Path) -> None:
        from src.application.access.acting import acting_principal

        served = serving_accounts(tmp_path)
        principal = _principal_of(served, _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}))))
        acted_as: list[Any] = []

        async def the_tool(_ctx: Any) -> None:
            acted_as.append(acting_principal())

        context = _context(served, "tools/call", principal, {"name": "artifact_query_stats", "arguments": {}})
        asyncio.run(enforce_tool_access(context, the_tool))

        assert acted_as == [principal]

    def test_a_permitted_call_reads_with_its_principals_scope(self, tmp_path: Path) -> None:
        """A tool call runs in a task of the session, not of its request: the scope is bound here, with
        the principal, or the call would read as the system does."""
        from src.application.artifacts.visibility import reader_scope

        nobody_reads_documents = (
            'forbid(principal, action in Action::"read", resource) '
            'when { resource is Collection && resource.kind == ArtifactKind::"document" };'
        )
        served = serving_accounts(tmp_path, deployment_policies=nobody_reads_documents)
        principal = _principal_of(served, _token(served, "ada", TokenScope(engagements=frozenset({ENGAGEMENT}))))
        read_with: list[Any] = []

        async def the_tool(_ctx: Any) -> None:
            read_with.append(reader_scope())

        context = _context(served, "tools/call", principal, {"name": "artifact_query_stats", "arguments": {}})
        asyncio.run(enforce_tool_access(context, the_tool))

        assert read_with == [served.access.visibility_of(principal)]
        assert not read_with[0].is_unrestricted and not read_with[0].admits("engagement", "document", "any")

    def test_a_message_that_reached_the_mount_without_a_principal_is_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)

        async def the_tool(_ctx: Any) -> None:
            raise AssertionError("reached the tool")

        context = _context(served, "tools/call", None, {"name": "artifact_query_stats", "arguments": {}})
        with pytest.raises(MCPError) as refusal:
            asyncio.run(enforce_tool_access(context, the_tool))

        assert refusal.value.data == {"code": "unauthenticated"}
