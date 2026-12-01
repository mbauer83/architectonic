"""The assurance status tool names the store's file only to the single local user (row 9.1).

A cleared reader may read the store's content; that is not a reason to know where its file lives on the
server. Over MCP no caller administers the deployment, so under accounts nobody is told.
"""

from __future__ import annotations

from pathlib import Path

from src.application.access.acting import acting_as
from src.domain.identity.principal import LOCAL_USER, Principal, PrincipalId, SessionCredential, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.mcp.assurance_mcp.read_tools import store_location_for_caller

_STORE = Path("/srv/architectonic/.arch-assurance/store.db")


def test_the_local_user_is_told_where_the_store_is() -> None:
    with acting_as(LOCAL_USER):
        assert store_location_for_caller(_STORE) == str(_STORE)


def test_an_account_on_a_token_is_not_told() -> None:
    token = TokenCredential("tok_1", "agent", TokenScope(frozenset({"ENG-A"})))
    with acting_as(Principal(PrincipalId("acc_cleared"), token)):
        assert store_location_for_caller(_STORE) is None


def test_an_account_in_a_session_is_not_told() -> None:
    with acting_as(Principal(PrincipalId("acc_cleared"), SessionCredential("ses_1"))):
        assert store_location_for_caller(_STORE) is None
