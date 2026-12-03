"""Account administration, and "disable user / revoke everything" as one action that also reaches open
streams (acceptance 1.1, 1.4b, 1.8a; C4, SC03, SC06).

Old behaviour: there were no accounts; an open event stream delivered to whoever had opened it, for ever.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.accounts import disable_account
from src.application.identity.sessions import end_sessions_of
from src.application.identity.tokens import mint_token, revoke_token
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.backend.authentication import Authentication
from src.infrastructure.rest.routers.events import event_bus
from tests.support.access_fixtures import ENGAGEMENT, ORIGIN, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, PASSWORD, account

_SCOPE = TokenScope(engagements=frozenset({ENGAGEMENT}))


def _owner(served: ServedAccounts) -> Any:
    account(served.identity, "owner", administrator=True)
    browser = served.client()
    assert served.log_in(browser, "owner").status_code == 200
    return browser


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
class TestAdministeringAccounts:
    def test_an_owner_creates_an_account_that_can_then_log_in(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, initial_password="allowed")
        owner = _owner(served)

        created = owner.post(
            "/admin/api/access/accounts", headers=served.page_headers,
            json={"login": "ada", "password": PASSWORD, "display_name": "Ada", "email": "ada@example.org"},
        )

        assert created.status_code == 201
        assert created.json()["state"] == "active" and created.json()["system_administrator"] is False
        assert served.log_in(served.client(), "ada").status_code == 200
        listed = owner.get("/admin/api/access/accounts").json()["items"]
        listed_as = {(entry["login"], entry["system_administrator"]) for entry in listed}
        assert listed_as == {("owner", True), ("ada", False)}

    def test_a_weak_password_and_a_taken_name_are_refused_naming_the_field(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, initial_password="allowed")
        owner = _owner(served)

        weak = owner.post(
            "/admin/api/access/accounts", headers=served.page_headers, json={"login": "ada", "password": "short"},
        )
        taken = owner.post(
            "/admin/api/access/accounts", headers=served.page_headers, json={"login": "OWNER", "password": PASSWORD},
        )

        assert [weak.status_code, taken.status_code] == [422, 422]
        assert weak.json()["detail"]["details"]["field_errors"][0]["field"] == "password"
        assert taken.json()["detail"]["details"]["field_errors"][0]["field"] == "login"

    def test_nobody_but_an_owner_reaches_account_administration(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")

        assert browser.get("/admin/api/access/accounts").status_code == 403
        assert browser.post(
            "/admin/api/access/accounts", headers=served.page_headers, json={"login": "x", "password": PASSWORD},
        ).status_code == 403

    def test_the_last_owner_cannot_be_disabled_or_demoted(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _owner(served)
        owner_id = owner.get("/api/access/me").json()["principal"]["id"]

        disabled = owner.patch(
            f"/admin/api/access/accounts/{owner_id}", headers=served.page_headers, json={"state": "disabled"},
        )
        demoted = owner.patch(
            f"/admin/api/access/accounts/{owner_id}", headers=served.page_headers, json={"system_administrator": False},
        )
        expired = owner.patch(
            f"/admin/api/access/accounts/{owner_id}", headers=served.page_headers, json={"expires_at": 1},
        )

        assert [disabled.status_code, demoted.status_code, expired.status_code] == [409, 409, 409]
        assert owner.get("/admin/api/access/accounts").status_code == 200

    def test_a_user_changes_their_own_password_and_the_old_one_stops_working(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")
        new = "nine green herons at dusk"

        wrong = browser.put(
            "/api/access/password", headers=served.page_headers, json={"current": "not it", "new": new},
        )
        changed = browser.put(
            "/api/access/password", headers=served.page_headers, json={"current": PASSWORD, "new": new},
        )

        assert (wrong.status_code, changed.status_code) == (422, 204)
        # Not a 401, which the page reads as "the session ended" and leaves for the login page on.
        assert wrong.json()["detail"]["details"]["field_errors"][0]["field"] == "current"
        assert browser.get("/api/modules").status_code == 401, "every session of the account ended"
        assert served.log_in(served.client(), "ada", PASSWORD).status_code == 401
        assert served.log_in(served.client(), "ada", new).status_code == 200


@pytest.mark.verifies("REQ@1796315253.eyGgboa")
class TestDisablingIsOneActionAndTakesEffectAtTheNextRequest:
    def test_within_one_request_of_the_disable_a_token_and_a_session_are_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _owner(served)
        ada = account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")
        token = mint_token(served.identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
        bearer = {"Authorization": f"Bearer {token.text}"}
        assert browser.get("/api/modules").status_code == 200
        assert served.client().get("/api/modules", headers=bearer).status_code == 200

        disabled = owner.patch(
            f"/admin/api/access/accounts/{ada.id}", headers=served.page_headers, json={"state": "disabled"},
        )

        assert disabled.status_code == 200 and disabled.json()["state"] == "disabled"
        assert browser.get("/api/modules").status_code == 401
        assert served.client().get("/api/modules", headers=bearer).status_code == 401
        assert served.log_in(served.client(), "ada").status_code == 401

    def test_enabling_again_does_not_bring_the_token_back(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _owner(served)
        ada = account(served.identity, "ada")
        token = mint_token(served.identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
        address = f"/admin/api/access/accounts/{ada.id}"
        owner.patch(address, headers=served.page_headers, json={"state": "disabled"})

        owner.patch(address, headers=served.page_headers, json={"state": "active"})

        bearer = {"Authorization": f"Bearer {token.text}"}
        assert served.client().get("/api/modules", headers=bearer).status_code == 401
        assert served.log_in(served.client(), "ada").status_code == 200


def _http_scope(path: str, headers: list[tuple[bytes, bytes]]) -> dict[str, Any]:
    return {
        "type": "http", "http_version": "1.1", "method": "GET", "scheme": "http", "path": path,
        "raw_path": path.encode(), "query_string": b"", "root_path": "", "server": ("localhost", 8000),
        "client": ("10.20.1.5", 40000), "headers": [(b"host", b"localhost:8000"), *headers], "state": {},
    }


async def _never() -> dict[str, Any]:
    await asyncio.Event().wait()
    return {}


async def _until(condition: Any, *, seconds: float = 5.0) -> None:
    async with asyncio.timeout(seconds):
        while not condition():
            await asyncio.sleep(0.01)


@pytest.mark.verifies("REQ@1796315253.eyGgboa")
class TestAnOpenStreamEndsWithItsCredential:
    @pytest.mark.parametrize("ending", ["disabled", "session ended", "token revoked"])
    def test_the_event_stream_stops_delivering_and_closes_when_its_credential_ends(
        self, tmp_path: Path, ending: str,
    ) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "owner", administrator=True)
        ada = account(served.identity, "ada")
        token = mint_token(served.identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
        if ending == "token revoked":
            credential = (b"authorization", f"Bearer {token.text}".encode())
        else:
            browser = served.client()
            served.log_in(browser, "ada")
            credential = (b"cookie", f"arch_session={browser.cookies.get('arch_session')}".encode())
        end = {
            "disabled": lambda: disable_account(served.identity, ada.id, now=NOW + 1),
            "session ended": lambda: end_sessions_of(served.identity, ada.id),
            "token revoked": lambda: revoke_token(served.identity, token.record.id, on_behalf_of=ada.id, now=NOW + 1),
        }[ending]
        sent: list[dict[str, Any]] = []

        async def collect(message: dict[str, Any]) -> None:
            sent.append(dict(message))

        def delivered() -> bytes:
            return b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")

        async def scenario() -> BaseException | None:
            stream = asyncio.ensure_future(
                served.app(_http_scope("/api/events", [credential]), _never, collect)
            )
            await _until(lambda: any(message["type"] == "http.response.start" for message in sent))
            await _until(lambda: len(event_bus._subscribers) > 0)
            await event_bus.publish({"type": "first_event"})
            await _until(lambda: b"first_event" in delivered())

            end()
            await event_bus.publish({"type": "second_event"})

            (outcome,) = await asyncio.wait_for(asyncio.gather(stream, return_exceptions=True), timeout=5)
            return outcome if isinstance(outcome, BaseException) else None

        asyncio.run(scenario())

        assert b"first_event" in delivered()
        assert b"second_event" not in delivered(), f"nothing is delivered once {ending}"
        bodies = [message for message in sent if message["type"] == "http.response.body"]
        assert bodies[-1].get("more_body", False) is False, "the stream was closed"

    @pytest.mark.parametrize("ending", ["revoked", "disabled"])
    def test_an_mcp_response_stream_stops_delivering_and_closes(self, tmp_path: Path, ending: str) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "owner", administrator=True)
        ada = account(served.identity, "ada")
        token = mint_token(served.identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
        step = asyncio.Event
        sent: list[dict[str, Any]] = []
        refused_by_send: list[str] = []

        async def scenario() -> None:
            proceed = step()

            async def an_mcp_stream(scope: Any, receive: Any, send: Any) -> None:
                await send({
                    "type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"text/event-stream; charset=utf-8")],
                })
                await send({"type": "http.response.body", "body": b"event: one\n\n", "more_body": True})
                await proceed.wait()
                try:
                    await send({"type": "http.response.body", "body": b"event: two\n\n", "more_body": True})
                    await send({"type": "http.response.body", "body": b"event: three\n\n", "more_body": True})
                except OSError as closed:
                    refused_by_send.append(str(closed))

            async def collect(message: dict[str, Any]) -> None:
                sent.append(dict(message))

            layer = Authentication(an_mcp_stream, access=served.access, is_public=lambda _method, _path: False)
            headers = [(b"authorization", f"Bearer {token.text}".encode())]
            stream = asyncio.ensure_future(layer(_http_scope("/mcp/read", headers), _never, collect))
            await _until(lambda: len(sent) == 2)
            if ending == "revoked":
                revoke_token(served.identity, token.record.id, on_behalf_of=ada.id, now=NOW + 1)
            else:
                disable_account(served.identity, ada.id, now=NOW + 1)
            proceed.set()
            await asyncio.wait_for(stream, timeout=5)

        asyncio.run(scenario())

        delivered = b"".join(message.get("body", b"") for message in sent[1:])
        assert delivered == b"event: one\n\n"
        assert sent[-1] == {"type": "http.response.body", "body": b"", "more_body": False}
        assert refused_by_send, "the stream's writer was told it is closed"

    def test_a_stream_whose_credential_still_holds_keeps_delivering(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        token = mint_token(served.identity, ada.id, name="agent", scope=_SCOPE, now=NOW)
        sent: list[dict[str, Any]] = []

        async def scenario() -> None:
            async def a_stream(scope: Any, receive: Any, send: Any) -> None:
                await send({
                    "type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")],
                })
                for part in (b"one", b"two", b"three"):
                    await send({"type": "http.response.body", "body": part, "more_body": True})
                await send({"type": "http.response.body", "body": b"", "more_body": False})

            async def collect(message: dict[str, Any]) -> None:
                sent.append(dict(message))

            layer = Authentication(a_stream, access=served.access, is_public=lambda _method, _path: False)
            headers = [(b"authorization", f"Bearer {token.text}".encode())]
            await layer(_http_scope("/mcp/read", headers), _never, collect)

        asyncio.run(scenario())

        assert b"".join(message.get("body", b"") for message in sent[1:]) == b"onetwothree"

    def test_the_origin_constant_matches_the_scope_these_tests_build(self) -> None:
        assert ORIGIN == "http://localhost:8000"
