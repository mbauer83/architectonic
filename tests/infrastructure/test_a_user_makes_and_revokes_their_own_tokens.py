"""The token surface, and the refusal to store a token as content (acceptance 1.4, 1.4a, 1.4c; C2, C3, SC21)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from mcp.shared.exceptions import MCPError

from src.domain.identity.token_text import is_token_text, mint_token_text
from src.infrastructure.mcp.operation_server import enforce_tool_access
from tests.infrastructure.test_every_operation_is_decided_for_its_principal import _context, _principal_of
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account, cleared

_DAY = 86400


def _browser(served: ServedAccounts, login: str, *, administrator: bool = False, assurance: bool = False) -> Any:
    holder = account(served.identity, login, administrator=administrator)
    if assurance:
        cleared(served.identity, holder, writes=True)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _mint(served: ServedAccounts, browser: Any, **request: Any) -> Any:
    return browser.post("/api/access/tokens", json={"name": "agent", **request}, headers=served.page_headers)


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
class TestMakingAToken:
    def test_a_token_made_without_choosing_reads_one_engagement_for_thirty_days(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")

        made = _mint(served, browser)

        assert made.status_code == 201
        record = made.json()["record"]
        assert record["scope"] == {
            "engagements": [ENGAGEMENT], "write": False, "spaces": [], "assurance": False, "destructive": False,
        }
        assert 30 * _DAY - 60 <= record["expires_at"] - record["created_at"] <= 30 * _DAY
        assert is_token_text(made.json()["token"])

    def test_the_token_works_as_a_bearer_and_is_listed_without_its_text(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        token = _mint(served, browser).json()["token"]

        assert served.client().get("/api/modules", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        listed = browser.get("/api/access/tokens")

        assert listed.status_code == 200
        assert token not in listed.text
        (record,) = listed.json()["items"]
        assert record["name"] == "agent" and record["last_used_at"] is not None

    def test_several_engagements_are_chosen_explicitly(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")

        made = _mint(served, browser, engagements=["ENG-A", "ENG-B"], write=True)

        assert made.json()["record"]["scope"]["engagements"] == ["ENG-A", "ENG-B"]
        assert made.json()["record"]["scope"]["write"] is True

    @pytest.mark.parametrize("days", [91, 0])
    def test_a_lifetime_beyond_ninety_days_is_refused(self, tmp_path: Path, days: int) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")

        refused = _mint(served, browser, lifetime_days=days)

        assert refused.status_code == 422
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "lifetime_days"
        assert browser.get("/api/access/tokens").json()["items"] == []

    def test_a_token_cannot_ask_for_administration_because_the_request_has_no_such_field(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "owner", administrator=True)

        asked = _mint(served, browser, administer=True, write=True)

        # Not dropped and answered as if understood: refused, and no token is made.
        assert asked.status_code == 422, asked.text
        assert browser.get("/api/access/tokens").json()["items"] == []

    def test_no_engagement_named_is_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")

        assert _mint(served, browser, engagements=[]).status_code == 422


class TestATokenDoesNotMakeOrRevokeTokens:
    """A leaked token must not be able to renew or widen itself."""

    def test_a_token_is_refused_making_revoking_and_acknowledging(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        made = _mint(served, browser, write=True).json()
        bearer = {"Authorization": f"Bearer {made['token']}"}
        client = served.client()

        refusals = [
            client.post("/api/access/tokens", json={"name": "another"}, headers=bearer),
            client.delete(f"/api/access/tokens/{made['record']['id']}", headers=bearer),
            client.put(f"/api/access/tokens/{made['record']['id']}/addresses-seen", headers=bearer),
        ]

        assert [refusal.status_code for refusal in refusals] == [403, 403, 403]
        assert {refusal.json()["detail"]["details"]["reason_code"] for refusal in refusals} == {"session_required"}

    def test_it_may_read_its_owners_token_list(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        token = _mint(served, browser).json()["token"]

        bearer = {"Authorization": f"Bearer {token}"}
        assert served.client().get("/api/access/tokens", headers=bearer).status_code == 200


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
class TestRevoking:
    def test_the_owner_revokes_and_the_token_is_refused_at_the_next_request(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        made = _mint(served, browser).json()
        bearer = {"Authorization": f"Bearer {made['token']}"}
        assert served.client().get("/api/modules", headers=bearer).status_code == 200

        revoked = browser.delete(f"/api/access/tokens/{made['record']['id']}", headers=served.page_headers)

        assert revoked.status_code == 204
        assert served.client().get("/api/modules", headers=bearer).status_code == 401

    def test_another_accounts_token_answers_404_and_keeps_working(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada, grace = _browser(served, "ada"), _browser(served, "grace")
        made = _mint(served, ada).json()

        refused = grace.delete(f"/api/access/tokens/{made['record']['id']}", headers=served.page_headers)

        assert refused.status_code == 404
        bearer = {"Authorization": f"Bearer {made['token']}"}
        assert served.client().get("/api/modules", headers=bearer).status_code == 200

    def test_a_system_administrator_lists_and_revokes_any_token_and_nobody_else_does(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada, owner = _browser(served, "ada"), _browser(served, "owner", administrator=True)
        made = _mint(served, ada).json()

        assert ada.get("/admin/api/access/tokens").status_code == 403
        listed = owner.get("/admin/api/access/tokens").json()["items"]
        revoked = owner.delete(f"/admin/api/access/tokens/{made['record']['id']}", headers=served.page_headers)

        assert [(token["id"], token["owner_login"]) for token in listed] == [(made["record"]["id"], "ada")]
        assert revoked.status_code == 204
        bearer = {"Authorization": f"Bearer {made['token']}"}
        assert served.client().get("/api/modules", headers=bearer).status_code == 401


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
class TestAUseFromANewAddressIsShown:
    def test_the_second_address_is_flagged_to_the_owner_and_to_admins_until_acknowledged(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, owner = _browser(served, "ada"), _browser(served, "owner", administrator=True)
        made = _mint(served, browser).json()
        bearer = {"Authorization": f"Bearer {made['token']}"}

        served.client(address="10.20.1.5").get("/api/modules", headers=bearer)
        (first,) = browser.get("/api/access/tokens").json()["items"]
        served.client(address="10.20.9.9").get("/api/modules", headers=bearer)
        (second,) = browser.get("/api/access/tokens").json()["items"]
        (seen_by_owner,) = owner.get("/admin/api/access/tokens").json()["items"]

        assert (first["last_address"], first["used_from_a_new_address"]) == ("10.20.1.5", False)
        assert (second["last_address"], second["used_from_a_new_address"]) == ("10.20.9.9", True)
        assert [address["address"] for address in second["addresses"] if address["flagged"]] == ["10.20.9.9"]
        assert seen_by_owner["used_from_a_new_address"] is True

        acknowledged = browser.put(
            f"/api/access/tokens/{made['record']['id']}/addresses-seen", headers=served.page_headers,
        )
        (third,) = browser.get("/api/access/tokens").json()["items"]
        assert acknowledged.status_code == 204 and third["used_from_a_new_address"] is False


class TestASingleUserBackendHasNoTokens:
    def test_the_token_surface_says_so(self) -> None:
        from fastapi.testclient import TestClient

        from src.infrastructure.backend.arch_backend_app import _build_app

        client = TestClient(_build_app(), base_url="http://localhost:8000")

        listed = client.get("/api/access/tokens")

        assert listed.status_code == 409
        assert listed.json()["detail"]["code"] == "not_configured"


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
class TestATokenIsNotStoredAsContent:
    """Acceptance 1.4a. Old behaviour: any text was stored."""

    _WRITES = [
        ("POST", "/api/entities", "summary"),
        ("POST", "/api/documents", "content"),
        ("POST", "/api/diagrams", "puml"),
        ("POST", "/api/scratchpads", "name"),
        ("POST", "/api/assurance/analyses", "description"),
    ]

    @pytest.mark.parametrize(("method", "path", "field"), _WRITES)
    def test_a_write_carrying_a_token_is_refused_with_a_code(
        self, tmp_path: Path, method: str, path: str, field: str,
    ) -> None:
        served = serving_accounts(tmp_path)
        # A cleared assurance writer, so that the store is within reach and the content check is what refuses.
        browser = _browser(served, "ada", assurance=True)
        leaked = mint_token_text()

        refused = browser.request(
            method, path, json={"name": "x", field: f"use {leaked} to connect"}, headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["code"] == "credential_in_content"
        assert leaked not in refused.text

    def test_a_token_nested_anywhere_in_the_body_is_found(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        body = {"name": "x", "properties": {"notes": ["ok", {"deep": mint_token_text()}]}}

        refused = browser.post("/api/entities", json=body, headers=served.page_headers)

        assert refused.json()["detail"]["code"] == "credential_in_content"

    def test_prose_that_names_the_format_is_not_refused_for_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser = _browser(served, "ada")
        looks_like_one = "arch_pat_" + "0" * 64 + "_00000000"
        body = {"name": "x", "summary": f"Tokens look like arch_pat_<random>_<crc>; {looks_like_one}"}

        response = browser.post("/api/entities", json=body, headers=served.page_headers)

        assert "credential_in_content" not in response.text

    def test_the_same_holds_in_a_single_user_backend(self) -> None:
        from fastapi.testclient import TestClient

        from src.infrastructure.backend.arch_backend_app import _build_app

        client = TestClient(_build_app(), base_url="http://localhost:8000")

        refused = client.post("/api/entities", json={"name": "x", "summary": mint_token_text()})

        assert refused.json()["detail"]["code"] == "credential_in_content"

    def test_a_write_tool_whose_arguments_carry_a_token_is_refused_before_it_runs(self, tmp_path: Path) -> None:
        from src.application.identity.tokens import mint_token
        from src.domain.identity.token_scope import TokenScope

        served = serving_accounts(tmp_path)
        holder = account(served.identity, "ada")
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        minted = mint_token(served.identity, holder.id, name="agent", scope=scope, now=NOW)
        principal = _principal_of(served, {"Authorization": f"Bearer {minted.text}"})
        ran: list[str] = []

        async def the_tool(_ctx: Any) -> None:
            ran.append("ran")

        arguments = {"artifact_type": "requirement", "name": "x", "summary": f"token: {minted.text}"}
        context = _context(served, "tools/call", principal, {"name": "artifact_create_entity", "arguments": arguments})
        with pytest.raises(MCPError) as refusal:
            asyncio.run(enforce_tool_access(context, the_tool))

        assert refusal.value.data == {"code": "credential_in_content"}
        assert minted.text not in refusal.value.message
        assert ran == []

    def test_a_read_tool_may_be_asked_about_a_token_text(self, tmp_path: Path) -> None:
        """Searching for a leaked token is how one is found; only storing it is refused."""
        from src.application.identity.tokens import mint_token
        from src.domain.identity.token_scope import TokenScope

        served = serving_accounts(tmp_path)
        holder = account(served.identity, "ada")
        minted = mint_token(
            served.identity, holder.id, name="agent", scope=TokenScope(engagements=frozenset({ENGAGEMENT})), now=NOW,
        )
        principal = _principal_of(served, {"Authorization": f"Bearer {minted.text}"})
        ran: list[str] = []

        async def the_tool(_ctx: Any) -> None:
            ran.append("ran")

        arguments = {"query": minted.text}
        context = _context(
            served, "tools/call", principal, {"name": "artifact_query_search_artifacts", "arguments": arguments},
        )
        asyncio.run(enforce_tool_access(context, the_tool))

        assert ran == ["ran"]
