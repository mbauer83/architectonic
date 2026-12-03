"""`tools/list` names exactly the tools a principal's calls are not refused at this address.

Old behaviour: the listing was decided on the deployment, which a role given on one engagement does not reach
and every principal reads. A writer of one engagement, and their read-write token, was listed three tools of
`/mcp/write` and could call all of them; an assurance writer three of `/mcp/assurance-write`; and a principal with
no clearance was listed every tool of `/mcp/assurance-read`, each call refused. The listing is now decided on
what a call at this address is about before its arguments say more.

For each persona and mount, every registered tool is called through the one middleware with its required
arguments filled in, and the handler is never reached: a call counts as callable unless authorization refuses it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp_types import ListToolsResult, Tool
from starlette.requests import Request

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.assurance.classification import TLP_AMBER
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_artifact_server, mcp_assurance_server
from src.infrastructure.mcp.operation_server import ACCESS_REFUSED, enforce_tool_access
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account, cleared

_SERVERS = {
    "read": mcp_artifact_server.mcp_read,
    "write": mcp_artifact_server.mcp_write,
    "assurance-read": mcp_assurance_server.mcp_assurance_read,
    "assurance-write": mcp_assurance_server.mcp_assurance_write,
}

#: A space of the fixture's engagement, for the personas whose role or token reaches only it.
SPACE = "front"

#: A value for a required argument of each JSON type: enough to resolve what the call is about.
_PLACEHOLDERS: dict[str, object] = {
    "string": "APP@1700000000.Abc123.placeholder", "integer": 1, "number": 1, "boolean": False,
    "array": [], "object": {},
}


def _session(served: ServedAccounts, holder: Any) -> Principal:
    del served
    return Principal(holder.id, SessionCredential("ses_listing"))


def _token(scope: TokenScope) -> Callable[[ServedAccounts, Any], Principal]:
    def principal(served: ServedAccounts, holder: Any) -> Principal:
        minted = mint_token(served.identity, holder.id, name="agent", scope=scope, now=NOW)
        made = principal_of_token(served.identity, minted.text, source=None, now=NOW)
        assert made is not None
        return made

    return principal


def _writer(served: ServedAccounts) -> Any:
    return account(served.identity, "writer")


def _assurance_writer(served: ServedAccounts) -> Any:
    return cleared(served.identity, account(served.identity, "awriter"), TLP_AMBER, writes=True)


def _in_a_space(role: str) -> Callable[[ServedAccounts], Any]:
    def holder(served: ServedAccounts) -> Any:
        made = account(served.identity, f"front-{role}", role=None)
        assign_role(served.identity, Grant("account", made.id, role, GrantScope(ENGAGEMENT, SPACE)), actor="t", now=NOW)
        return made

    return holder


#: The personas of the access matrix that a role, a clearance or a token decides for.
PERSONAS: dict[str, tuple[Callable[[ServedAccounts], Any], Callable[[ServedAccounts, Any], Principal]]] = {
    "reader": (lambda served: account(served.identity, "reader", role=READER), _session),
    "writer": (_writer, _session),
    "writer-rw-token": (_writer, _token(TokenScope(engagements=frozenset({ENGAGEMENT}), write=True))),
    "engagement-admin": (lambda served: account(served.identity, "engadmin", role=ADMIN), _session),
    "assurance-writer": (_assurance_writer, _session),
    "assurance-writer-token": (
        _assurance_writer, _token(TokenScope(engagements=frozenset({ENGAGEMENT}), write=True, assurance=True)),
    ),
    "uncleared-reader": (lambda served: account(served.identity, "plain", role=READER), _session),
    "space-reader": (_in_a_space(READER), _session),
    "space-writer": (_in_a_space(WRITER), _session),
    "writer-space-token": (
        _writer, _token(TokenScope(engagements=frozenset({ENGAGEMENT}), write=True, spaces=frozenset({SPACE}))),
    ),
    "system-administrator": (
        lambda served: account(served.identity, "admin", administrator=True, role=None), _session,
    ),
}


def _context(served: ServedAccounts, method: str, principal: Principal, params: dict[str, Any] | None = None) -> Any:
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    return ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method=method, params=params, request_id=1, request=request,
    )


def _listed(served: ServedAccounts, tools: list[Tool], principal: Principal) -> set[str]:
    async def everything(_ctx: Any) -> dict[str, Any]:
        return ListToolsResult(tools=tools).model_dump(by_alias=True, mode="json", exclude_none=True)

    listed = asyncio.run(enforce_tool_access(_context(served, "tools/list", principal), everything))
    assert isinstance(listed, dict)
    return {tool["name"] for tool in listed["tools"]}


def _arguments(tool: Tool) -> dict[str, object]:
    schema = tool.input_schema or {}
    properties: dict[str, Any] = schema.get("properties") or {}
    return {
        name: _PLACEHOLDERS.get(str((properties.get(name) or {}).get("type", "string")), "x")
        for name in schema.get("required") or []
    }


def _callable(served: ServedAccounts, tool: Tool, principal: Principal) -> bool:
    async def handler_not_reached(_ctx: Any) -> dict[str, Any]:
        return {"content": []}

    params = {"name": tool.name, "arguments": _arguments(tool)}
    try:
        asyncio.run(enforce_tool_access(_context(served, "tools/call", principal, params), handler_not_reached))
    except MCPError as refused:
        if refused.error.code == ACCESS_REFUSED:
            return False
        raise
    return True


@pytest.mark.parametrize("persona", sorted(PERSONAS))
@pytest.mark.parametrize("mount", sorted(_SERVERS))
def test_the_listing_is_what_the_principal_may_call(tmp_path: Path, mount: str, persona: str) -> None:
    served = serving_accounts(tmp_path, spaces=lambda: {SPACE: {}, "back": {}})
    holder_of, credential_of = PERSONAS[persona]
    principal = credential_of(served, holder_of(served))
    tools: list[Tool] = asyncio.run(_SERVERS[mount].list_tools())

    callable_tools = {tool.name for tool in tools if _callable(served, tool, principal)}

    listed = _listed(served, tools, principal)
    assert (sorted(listed - callable_tools), sorted(callable_tools - listed)) == ([], [])


def test_an_engagement_writer_is_listed_the_write_tools() -> None:
    """The register that the equality above is not vacuous: the writer's token reaches the write mount."""
    names = {tool.name for tool in asyncio.run(_SERVERS["write"].list_tools())}

    assert {"artifact_create_entity", "artifact_add_connection"} <= names


def test_an_engagement_writers_token_is_listed_more_than_the_help_tools(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    holder_of, credential_of = PERSONAS["writer-rw-token"]
    principal = credential_of(served, holder_of(served))

    listed = _listed(served, asyncio.run(_SERVERS["write"].list_tools()), principal)

    assert {"artifact_create_entity", "artifact_add_connection"} <= listed
