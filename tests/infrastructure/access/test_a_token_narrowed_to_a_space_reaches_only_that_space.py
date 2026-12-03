"""A token that names spaces reaches what those spaces hold, and nothing else of the engagement. [SC02, R1]

Its owner reads the whole engagement. The token is narrowed to the space `front`, which holds the group
`open`; `back` holds `closed`. Over REST and over an MCP read tool, the token reads `open` and finds
nothing of `closed`; a browser session of the same account still reads both. What no space holds — a
candidate architecture — is refused to the token by the decision, as the engagement as a whole is.

Old behaviour: a token's `spaces` were stored and shown, and no decision read them, so a token narrowed to
`front` read `back` as its owner did.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp.types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import READER
from src.application.access.scope_mask import Cell
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.identity.principal import Principal
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import OPEN_A, SHUT_A, two_group_repository

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
_SEARCH = "artifact_query_search_artifacts"
_FRONT = TokenScope(engagements=frozenset({ENGAGEMENT}), spaces=frozenset({"front"}))


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[ServedAccounts, Path, str]:
    tmp_path = tmp_path_factory.mktemp("token-spaces")
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES))
    ada = account(accounts.identity, "ada", role=READER)
    minted = mint_token(accounts.identity, ada.id, name="front only", scope=_FRONT, now=NOW)
    return accounts, root, minted.text


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _bearer(text: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {text}"}


def _principal(accounts: ServedAccounts, text: str) -> Principal:
    principal = principal_of_token(accounts.identity, text, source=None, now=NOW)
    assert principal is not None
    return principal


class TestOverRest:
    def test_the_token_reads_its_space_and_not_the_other(self, served: tuple[ServedAccounts, Path, str]) -> None:
        accounts, root, token = served
        _serve(root)
        client = accounts.client()

        assert client.get(f"/api/entities/{OPEN_A}", headers=_bearer(token)).status_code == 200
        assert client.get(f"/api/entities/{SHUT_A}", headers=_bearer(token)).status_code == 404
        listed = client.get("/api/entities", headers=_bearer(token), params={"limit": 50})
        assert listed.status_code == 200
        assert OPEN_A in listed.text and SHUT_A not in listed.text

    def test_a_session_of_the_same_account_reads_both(self, served: tuple[ServedAccounts, Path, str]) -> None:
        accounts, root, _token = served
        _serve(root)
        browser = accounts.client()
        assert accounts.log_in(browser, "ada").status_code == 200

        assert browser.get(f"/api/entities/{OPEN_A}").status_code == 200
        assert browser.get(f"/api/entities/{SHUT_A}").status_code == 200

    def test_what_no_space_holds_is_refused_to_the_token(self, served: tuple[ServedAccounts, Path, str]) -> None:
        accounts, root, token = served
        _serve(root)

        refused = accounts.client().get("/api/candidates", headers=_bearer(token))

        assert refused.status_code == 403, refused.text
        assert refused.json()["detail"]["details"]["reason_code"] == "token_space"


def _search_tool(accounts: ServedAccounts, principal: Principal, root: Path) -> str:
    """`artifact_query_search_artifacts` as the read mount takes it: decided and bound by its middleware."""
    request = Request({"type": "http", "app": accounts.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    arguments = {"query": "widget", "limit": 50, "repo_root": str(root)}
    params = {"name": _SEARCH, "arguments": arguments}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params=params, request_id=1, request=request,
    )
    entry = mcp_artifact_server.mcp_read._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=_SEARCH, arguments=arguments))

    try:
        answer = asyncio.run(enforce_tool_access(context, the_tool))
    except MCPError as refusal:
        return f"refused {refusal.data}"
    return str(answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else answer)


class TestOverMcp:
    def test_the_token_reads_its_space_and_not_the_other(self, served: tuple[ServedAccounts, Path, str]) -> None:
        accounts, root, token = served
        _serve(root)

        found = _search_tool(accounts, _principal(accounts, token), root)

        assert OPEN_A in found
        assert SHUT_A not in found and "Widget Gamma" not in found

    def test_the_mask_of_the_token_holds_its_space_alone(self, served: tuple[ServedAccounts, Path, str]) -> None:
        accounts, _root, token = served
        mask = accounts.access.mask_of(_principal(accounts, token))

        assert mask.permits("read", Cell(ENGAGEMENT, "front", "entity"))
        assert not mask.permits("read", Cell(ENGAGEMENT, "back", "entity"))
        assert not mask.permits("read", Cell(ENGAGEMENT, None, "entity"))
