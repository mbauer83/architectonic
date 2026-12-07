"""Signing in is limited per client address and over every address together. [E5, B196]

A step of signing in made by nobody has no principal to count against: a login, a password reset asked for or
redeemed, a single sign-on, an OAuth client registering, asking for an authorization or exchanging a token.
Each is counted against the address it comes from and against every address together, so neither one address
nor a crowd of them can make the deployment check passwords, send mail or hold sign-ins without end, or push
out the sign-ins already in progress.

Only those steps are counted. What answers before sign-in and costs nothing — the access state the login page
reads on every load, above all — is not, so a busy login page does not spend the budget sign-ins need. The
steps are the route-policy rows marked `sign_in` and the authorization server's `OAUTH_SIGN_IN_ENDPOINTS`; an
address answering before sign-in that neither names is not counted.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from src.config.limits_settings import limits_settings_from
from src.infrastructure.backend import limits_before_sign_in
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.backend.limits_before_sign_in import is_sign_in_by_nobody
from src.infrastructure.backend.mcp_oauth_routes import OAUTH_ENDPOINTS, OAUTH_SIGN_IN_ENDPOINTS
from src.infrastructure.rest.rate_limits import RateLimits, install_rate_limits
from src.infrastructure.rest.request_counters import InProcessCounters
from src.infrastructure.rest.route_policy import BY_OPERATION, ROUTE_POLICY, RoutePolicyError
from tests.support.access_fixtures import OFFICE_ADDRESS, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.identity_provider import TestProvider

ORIGIN = "https://localhost:8443"
_CLIENT_ID = "https://client.example/mcp-client.json"
_REDIRECT = "http://127.0.0.1:7777/callback"
_DOCUMENT = json.dumps({
    "client_id": _CLIENT_ID, "client_name": "Example Agent", "redirect_uris": [_REDIRECT],
}).encode()
_ASKED = {
    "response_type": "code", "client_id": _CLIENT_ID, "redirect_uri": _REDIRECT, "resource": f"{ORIGIN}/mcp/read",
    "state": "s", "code_challenge": "c" * 43, "code_challenge_method": "S256",
}
#: More than the authorization server or single sign-on holds in flight.
_FLOOD = 2001


class _Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _limited(served: ServedAccounts, clock: _Clock | None = None, **limits: int) -> ServedAccounts:
    counters = InProcessCounters(clock) if clock is not None else InProcessCounters()
    install_rate_limits(served.app, RateLimits(replace(limits_settings_from({}), **limits), counters))
    return served


def _wrong_login(served: ServedAccounts, address: str) -> Any:
    browser = served.client(address=address)
    return browser.post(
        "/api/access/session", json={"login": "ada", "password": "wrong"}, headers=served.page_headers,
    )


def _from(address: str) -> dict[str, str]:
    """What a declared proxy at the office address says of the client it forwards."""
    return {"X-Forwarded-For": address}


def _crowd(number: int) -> str:
    return f"198.51.{number // 250}.{number % 250 + 1}"


#: The steps of signing in the owner named (B196): password sign-in, a reset asked for, a link redeemed, a single
#: sign-on started and completed; and the authorization server's `/authorize`, `/register` and `/token`.
_SIGN_IN_OPERATIONS = frozenset({
    "access_open_session", "access_create_password_reset", "access_replace_password_by_link",
    "access_open_single_sign_on", "access_complete_single_sign_on",
})
_OAUTH_METHODS = {"/authorize": "GET", "/register": "POST", "/token": "POST"}
_COUNTED = sorted(
    [(row.method, row.template) for row in ROUTE_POLICY if row.sign_in]
    + [(_OAUTH_METHODS[path], path) for path in OAUTH_SIGN_IN_ENDPOINTS]
)
_UNCOUNTED = sorted(
    [(row.method, row.template) for row in ROUTE_POLICY if row.gate == "public" and not row.sign_in]
    + [("POST", path) for path in OAUTH_ENDPOINTS - OAUTH_SIGN_IN_ENDPOINTS]
    + [("GET", "/.well-known/oauth-authorization-server")]
)


def _served_with_room_for_one(tmp_path: Path) -> ServedAccounts:
    return _limited(
        serving_accounts(tmp_path, transport="https", public_origin=ORIGIN, provider=TestProvider()),
        address_sign_ins_per_minute=1,
    )


def _scope(method: str, path: str, *, principal: object = None) -> dict[str, Any]:
    return {"type": "http", "method": method, "path": path, "state": {PRINCIPAL_KEY: principal}}


class TestWhatIsCounted:
    def test_the_counted_operations_are_the_steps_of_signing_in(self) -> None:
        assert {row.operation_id for row in ROUTE_POLICY if row.sign_in} == _SIGN_IN_OPERATIONS
        assert frozenset({"/authorize", "/register", "/token"}) == OAUTH_SIGN_IN_ENDPOINTS

    @pytest.mark.parametrize(("method", "path"), _COUNTED)
    def test_each_step_of_signing_in_spends_the_addresss_budget(
        self, tmp_path: Path, method: str, path: str,
    ) -> None:
        served = _served_with_room_for_one(tmp_path)
        browser = served.client()

        asked = browser.request(method, path, headers=served.page_headers, follow_redirects=False)
        after = _wrong_login(served, OFFICE_ADDRESS)

        assert asked.status_code != 429, asked.text
        assert after.status_code == 429, after.text

    @pytest.mark.parametrize(("method", "path"), _UNCOUNTED)
    def test_what_answers_before_sign_in_and_signs_nobody_in_is_not_counted(
        self, tmp_path: Path, method: str, path: str,
    ) -> None:
        served = _served_with_room_for_one(tmp_path)
        account(served.identity, "ada")
        browser = served.client()

        asked = [
            browser.request(method, path, headers=served.page_headers, follow_redirects=False).status_code
            for _ in range(3)
        ]

        assert 429 not in asked
        assert _wrong_login(served, OFFICE_ADDRESS).status_code == 401

    def test_the_login_pages_reads_of_the_access_state_leave_sign_in_its_budget(self, tmp_path: Path) -> None:
        served = _limited(serving_accounts(tmp_path), address_sign_ins_per_minute=2)
        account(served.identity, "ada")
        page = served.client(address="203.0.113.7")

        assert all(page.get("/api/access/me").status_code == 200 for _ in range(10))
        assert [_wrong_login(served, "203.0.113.7").status_code for _ in range(2)] == [401, 401]

    def test_an_address_answering_before_sign_in_is_counted_only_when_its_row_says_so(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        future = replace(BY_OPERATION["access_read_state"], template="/api/access/future")
        unclaimed = _scope("GET", "/api/access/future")
        assert not is_sign_in_by_nobody(unclaimed)

        monkeypatch.setattr(limits_before_sign_in, "row_for_request", lambda method, path: future)
        assert not is_sign_in_by_nobody(unclaimed)

        monkeypatch.setattr(
            limits_before_sign_in, "row_for_request", lambda method, path: replace(future, sign_in=True),
        )
        assert is_sign_in_by_nobody(unclaimed)
        assert not is_sign_in_by_nobody(_scope("GET", "/api/access/future", principal=object()))

    def test_only_a_public_operation_can_be_a_step_of_signing_in(self) -> None:
        with pytest.raises(RoutePolicyError, match="only a public operation"):
            replace(BY_OPERATION["access_close_session"], sign_in=True)

    def test_the_document_declares_429_on_the_steps_of_signing_in_and_not_on_the_reads(
        self, tmp_path: Path,
    ) -> None:
        paths = serving_accounts(tmp_path).app.openapi()["paths"]
        public = [row for row in ROUTE_POLICY if row.gate == "public"]

        declared = {row.operation_id for row in public if "429" in paths[row.template][row.method.lower()]["responses"]}

        assert declared == {row.operation_id for row in public if row.sign_in}


class TestOneAddress:
    def test_past_its_limit_an_address_is_refused_and_told_when_to_ask_again(self, tmp_path: Path) -> None:
        served = _limited(serving_accounts(tmp_path), address_sign_ins_per_minute=3)
        account(served.identity, "ada")

        answers = [_wrong_login(served, "203.0.113.7").status_code for _ in range(4)]
        refused = _wrong_login(served, "203.0.113.7")

        assert answers[:3] == [401, 401, 401] and answers[3] == 429
        assert refused.json()["detail"]["details"]["limit"] == "address_sign_ins_per_minute"
        assert int(refused.headers["retry-after"]) >= 1

    def test_another_address_is_still_answered(self, tmp_path: Path) -> None:
        served = _limited(serving_accounts(tmp_path), address_sign_ins_per_minute=2)
        account(served.identity, "ada")
        for _ in range(3):
            _wrong_login(served, "203.0.113.7")

        assert _wrong_login(served, "203.0.113.8").status_code == 401

    def test_the_authorization_servers_endpoints_are_counted_too(self, tmp_path: Path) -> None:
        served = _limited(
            serving_accounts(tmp_path, transport="https", public_origin=ORIGIN), address_sign_ins_per_minute=2,
        )
        browser = served.client()

        answered = [browser.post("/register", json={"redirect_uris": [_REDIRECT]}).status_code for _ in range(3)]

        assert answered == [201, 201, 429]

    def test_a_signed_in_caller_is_not_counted(self, tmp_path: Path) -> None:
        served = _limited(serving_accounts(tmp_path), address_sign_ins_per_minute=2)
        account(served.identity, "ada")
        browser = served.client()
        assert served.log_in(browser, "ada").status_code == 200

        assert all(browser.get("/api/access/me").status_code == 200 for _ in range(5))


class TestEveryAddressTogether:
    def test_a_crowd_of_addresses_meets_the_overall_limit(self, tmp_path: Path) -> None:
        served = _limited(serving_accounts(tmp_path), sign_ins_per_minute=3)
        account(served.identity, "ada")

        answers = [_wrong_login(served, f"203.0.113.{number}").status_code for number in range(1, 5)]
        refused = _wrong_login(served, "203.0.113.99")

        assert answers == [401, 401, 401, 429]
        assert refused.json()["detail"]["details"]["limit"] == "sign_ins_per_minute"

    def test_a_flood_does_not_push_out_an_authorization_in_progress(self, tmp_path: Path) -> None:
        served = serving_accounts(
            tmp_path, transport="https", public_origin=ORIGIN, client_documents={_CLIENT_ID: _DOCUMENT},
            trusted_proxies=[OFFICE_ADDRESS],
        )
        assert served.access.oauth is not None
        browser = served.client()
        started = browser.get("/authorize", params=_ASKED, headers=_from("192.0.2.1"), follow_redirects=False)
        request_id = started.headers["location"].rpartition("request=")[2]

        for number in range(_FLOOD):
            if browser.get(
                "/authorize", params=_ASKED, headers=_from(_crowd(number)), follow_redirects=False,
            ).status_code == 429:
                break

        assert served.access.oauth.pending(request_id) is not None

    def test_a_flood_does_not_push_out_a_single_sign_on_in_progress(self, tmp_path: Path) -> None:
        provider, clock = TestProvider(), _Clock()
        served = _limited(serving_accounts(tmp_path, provider=provider, trusted_proxies=[OFFICE_ADDRESS]), clock)
        person = served.client()
        page = person.get("/api/access/sso/login", headers=_from("192.0.2.1"))
        onward = re.search(r'content="0;url=([^"]+)"', page.text)
        assert onward is not None
        crowd = served.client()

        for number in range(_FLOOD):
            if crowd.get("/api/access/sso/login", headers=_from(_crowd(number))).status_code == 429:
                break
        clock.now += 60  # the flood has stopped, and the limits have room again
        back = person.get(provider.authorize(onward.group(1).replace("&amp;", "&")), headers=_from("192.0.2.1"))

        assert back.status_code == 200
        assert person.get("/api/access/me").json()["authenticated"] is True
