"""An MCP session identifier never authenticates (EVAL P2 item 14).

The MCP security best practices forbid session-as-authentication. Stateless streamable HTTP is the default,
so no session is issued at all; a deployment may turn sessions on (`ARCH_MCP_STATELESS_HTTP=0`), and then a
session's messages are handled in a task its first request started. Every message is still judged by its own
request's credential: a session opened by one account and carried by another's token acts as the other, and
carried by no credential is refused before it reaches the server.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.identity.tokens import mint_token
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ACCEPT = {"Accept": "application/json, text/event-stream"}
_INITIALIZE = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}
_CALL = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "artifact_query_stats", "arguments": {}}}


def _token(served: ServedAccounts, login: str, engagement: str) -> tuple[str, dict[str, str]]:
    holder = account(served.identity, login)
    scope = TokenScope(engagements=frozenset({engagement}))
    minted = mint_token(served.identity, holder.id, name="agent", scope=scope, now=NOW)
    return holder.id, {"Authorization": f"Bearer {minted.text}"}


def _opened(client: Any, credential: dict[str, str]) -> dict[str, str]:
    """A session opened on the read mount with `credential`: the headers that carry it."""
    opened = client.post("/mcp/read", json=_INITIALIZE, headers={**credential, **_ACCEPT})
    assert opened.status_code == 200, opened.text
    session = {"Mcp-Session-Id": opened.headers["mcp-session-id"], "Mcp-Protocol-Version": "2025-06-18", **_ACCEPT}
    initialized = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    client.post("/mcp/read", json=initialized, headers={**credential, **session})
    return session


def test_by_default_no_session_is_issued(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ARCH_MCP_STATELESS_HTTP", raising=False)
    served = serving_accounts(tmp_path)
    _ada, ada = _token(served, "ada", ENGAGEMENT)

    with served.client() as client:
        opened = client.post("/mcp/read", json=_INITIALIZE, headers={**ada, **_ACCEPT})

    assert opened.status_code == 200
    assert "mcp-session-id" not in opened.headers


class TestWhereADeploymentTurnsSessionsOn:
    @pytest.fixture
    def served(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ServedAccounts:
        monkeypatch.setenv("ARCH_MCP_STATELESS_HTTP", "0")
        return serving_accounts(tmp_path)

    def test_a_message_on_the_session_acts_as_its_own_credential_not_the_openers(self, served: ServedAccounts) -> None:
        _ada, ada = _token(served, "ada", ENGAGEMENT)
        bob_id, bob = _token(served, "bob", "ENG-ELSEWHERE")

        with served.client() as client:
            session = _opened(client, ada)
            as_ada = client.post("/mcp/read", json=_CALL, headers={**ada, **session})
            as_bob = client.post("/mcp/read", json=_CALL, headers={**bob, **session})

        assert as_ada.status_code == 200 and '"isError":true' not in as_ada.text
        assert "token_engagement" in as_bob.text, "bob's message was answered with ada's authority"
        last = served.access.decision_log.decisions(limit=1).items[0]
        assert (last.principal_id, last.outcome, last.reason) == (bob_id, "deny", "token_engagement")

    def test_a_message_on_the_session_with_no_credential_is_refused(self, served: ServedAccounts) -> None:
        _ada, ada = _token(served, "ada", ENGAGEMENT)

        with served.client() as client:
            session = _opened(client, ada)
            bare = client.post("/mcp/read", json=_CALL, headers=session)

        assert bare.status_code == 401
