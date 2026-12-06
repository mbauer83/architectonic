"""The authentication layer over the whole application (acceptance 1.2, 1.2a, 1.2c, 1.3, 1.6, 1.8; C16, SC19).

Old behaviour, for every refusal below: the backend answered whoever reached its port.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.identity.context import IdentityPeriods
from src.domain.clock import frozen_now
from src.domain.identity.password_rule import CONDITIONS, MAXIMUM_LENGTH, MINIMUM_LENGTH
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.backend.authentication import REQUEST_HEADER
from tests.support.access_fixtures import OFFICE_ADDRESS, ORIGIN, serving_accounts
from tests.support.identity_fixtures import NOW, PASSWORD, account

_PROTECTED = ["/api/modules", "/api/entities", "/api/events", "/admin/api/server-info", "/openapi.json", "/docs"]


def _code(response) -> str:  # type: ignore[no-untyped-def]
    return str(response.json()["detail"]["code"])


def _reason(response) -> str:  # type: ignore[no-untyped-def]
    return str(response.json()["detail"]["details"]["reason_code"])


@pytest.mark.verifies("REQ@1796315253.gTbxSyo")
class TestWithoutACredential:
    @pytest.mark.parametrize("path", _PROTECTED)
    def test_a_protected_address_answers_401(self, tmp_path: Path, path: str) -> None:
        served = serving_accounts(tmp_path)

        response = served.client().get(path)

        assert response.status_code == 401
        assert _code(response) == "unauthenticated"
        assert response.headers["www-authenticate"] == "Bearer"

    @pytest.mark.parametrize("mount", ["/mcp/read", "/mcp/write", "/mcp/assurance-read", "/mcp/assurance-write"])
    def test_an_mcp_mount_answers_401_and_a_session_id_authenticates_nothing(self, tmp_path: Path, mount: str) -> None:
        served = serving_accounts(tmp_path)
        initialize = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

        bare = served.client().post(mount, json=initialize)
        with_session_id = served.client().post(mount, json=initialize, headers={"Mcp-Session-Id": "0" * 32})

        assert (bare.status_code, with_session_id.status_code) == (401, 401)

    @pytest.mark.parametrize("path", ["/health", "/"])
    def test_the_health_check_and_the_applications_own_files_need_none(self, tmp_path: Path, path: str) -> None:
        served = serving_accounts(tmp_path)

        assert served.client().get(path).status_code != 401

    def test_the_access_state_is_readable_and_says_nobody_is_logged_in(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)

        state = served.client().get("/api/access/me")

        assert state.status_code == 200
        assert state.json() == {
            "mode": "required", "transport": "http", "authenticated": False, "principal": None,
            "client_address": OFFICE_ADDRESS, "notices": [], "mask": None, "sso": None,
            "engagements": [], "grants": None, "engagement": None,
            "password_rule": {
                "minimum_length": MINIMUM_LENGTH, "maximum_length": MAXIMUM_LENGTH, "conditions": list(CONDITIONS),
            },
        }


class TestLoggingIn:
    def test_a_login_admits_the_following_requests(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        browser = served.client()

        logged_in = served.log_in(browser, "ada")

        assert logged_in.status_code == 200
        assert logged_in.json()["principal"] == {
            "id": ada.id, "login": "ada", "display_name": "Ada", "system_administrator": False, "credential": "session",
            "password_change_required": False,
            "profile": {
                "email": "ada@example.org", "origin": "local", "provider": None, "provider_label": None,
                "expires_at": None, "groups": [],
            },
        }
        assert browser.get("/api/modules").status_code == 200
        assert browser.get("/api/access/me").json()["authenticated"] is True

    def test_another_browser_is_not_admitted_by_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        served.log_in(served.client(), "ada")

        assert served.client().get("/api/modules").status_code == 401

    def test_an_unknown_account_and_a_wrong_password_read_the_same(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")

        wrong_password = served.log_in(served.client(), "ada", "not the password")
        unknown_account = served.log_in(served.client(), "nobody", "not the password")

        assert (wrong_password.status_code, unknown_account.status_code) == (401, 401)
        assert wrong_password.json()["detail"]["message"] == unknown_account.json()["detail"]["message"]
        assert wrong_password.json()["detail"]["details"] is unknown_account.json()["detail"]["details"] is None

    def test_the_attempt_after_the_limit_is_refused_like_any_other(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, periods=IdentityPeriods(login_failure_limit=2))
        account(served.identity, "ada")
        browser = served.client()
        failures = [served.log_in(browser, "ada", "wrong") for _ in range(2)]

        locked = served.log_in(browser, "ada", PASSWORD)

        assert locked.status_code == 401
        assert locked.json()["detail"]["message"] == failures[0].json()["detail"]["message"]

    def test_wrong_passwords_from_one_address_do_not_keep_the_holder_out_at_another_and_the_holder_is_told(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path, periods=IdentityPeriods(login_failure_limit=2))
        account(served.identity, "ada")
        elsewhere = served.client(address="10.20.9.9")
        for _ in range(3):
            served.log_in(elsewhere, "ada", "wrong")

        held_back = served.log_in(elsewhere, "ada", PASSWORD)
        holder = served.log_in(served.client(), "ada", PASSWORD)

        assert held_back.status_code == 401
        assert holder.status_code == 200
        (notice,) = holder.json()["notices"]
        assert notice["kind"] == "wrong-passwords-on-own-account"
        assert notice["detail"].startswith("2 wrong passwords were tried on your account since you last signed in, "
                                           "the latest from 10.20.9.9.")
        assert served.client().get("/api/access/me").json()["notices"] == []

    def test_logging_out_ends_the_session_on_the_server(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")
        cookie = browser.cookies.get("arch_session")

        logged_out = browser.delete("/api/access/session", headers=served.page_headers)

        assert logged_out.status_code == 204
        assert "Max-Age=0" in logged_out.headers["set-cookie"]
        replayed = served.client()
        replayed.cookies.set("arch_session", cookie)
        assert replayed.get("/api/modules").status_code == 401

    def test_a_session_ends_when_idle_and_at_its_absolute_age(self, tmp_path: Path) -> None:
        periods = IdentityPeriods(session_idle_seconds=1800, session_absolute_seconds=12 * 3600)
        served = serving_accounts(tmp_path, periods=periods)
        account(served.identity, "ada")
        idle, busy = served.client(), served.client()
        with frozen_now(NOW):
            served.log_in(idle, "ada")
            served.log_in(busy, "ada")

        with frozen_now(NOW + 1799):
            assert idle.get("/api/modules").status_code == 200
        with frozen_now(NOW + 1799 + 1800):
            assert idle.get("/api/modules").status_code == 401
        for minutes in range(20, 12 * 60, 20):
            with frozen_now(NOW + minutes * 60):
                assert busy.get("/api/modules").status_code == 200, minutes
        with frozen_now(NOW + 12 * 3600):
            assert busy.get("/api/modules").status_code == 401

    def test_an_owner_is_told_what_happened_since_their_last_login_once(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "owner", administrator=True)
        account(served.identity, "ada")
        with served.identity.store.writing() as change:
            change.add_notice(at=NOW, kind="administrator-recovered", detail="An owner was reset by OS user root.")

        assert served.log_in(served.client(), "ada").json()["notices"] == []
        first = served.log_in(served.client(), "owner").json()["notices"]
        second = served.log_in(served.client(), "owner").json()["notices"]

        assert [notice["kind"] for notice in first] == ["administrator-recovered"]
        assert second == []


class TestTheSessionCookie:
    """Acceptance 1.2a: the attributes follow the stated transport, never the request."""

    def test_over_http_it_is_host_only_httponly_strict_and_unprefixed(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, transport="http", public_origin=ORIGIN)
        account(served.identity, "ada")

        cookie = served.log_in(served.client(), "ada").headers["set-cookie"]
        name, _, attributes = cookie.partition("=")

        assert name == "arch_session"
        assert {part.strip() for part in attributes.split(";")[1:]} == {
            "Max-Age=43200", "Path=/", "HttpOnly", "SameSite=Strict",
        }
        assert "Secure" not in cookie and "Domain" not in cookie

    def test_over_https_it_is_prefixed_and_secure(self, tmp_path: Path) -> None:
        origin = "https://localhost:8000"
        served = serving_accounts(tmp_path, transport="https", public_origin=origin)
        account(served.identity, "ada")
        browser = served.client()

        cookie = served.log_in(browser, "ada").headers["set-cookie"]
        name, _, attributes = cookie.partition("=")

        assert name == "__Host-arch_session"
        assert {part.strip() for part in attributes.split(";")[1:]} == {
            "Max-Age=43200", "Path=/", "HttpOnly", "SameSite=Strict", "Secure",
        }
        assert "Domain" not in cookie
        assert browser.get("/api/modules").status_code == 200

    def test_the_other_transports_cookie_name_is_not_accepted(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, transport="https", public_origin="https://localhost:8000")
        account(served.identity, "ada")
        browser = served.client()
        session_id = served.log_in(browser, "ada").headers["set-cookie"].split(";")[0].split("=", 1)[1]
        downgraded = served.client()
        downgraded.cookies.set("arch_session", session_id)

        assert downgraded.get("/api/modules").status_code == 401

    def test_a_new_id_at_every_login_and_the_old_one_ended(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        served.log_in(browser, "ada")
        first = browser.cookies.get("arch_session")

        served.log_in(browser, "ada")

        assert browser.cookies.get("arch_session") != first
        replayed = served.client()
        replayed.cookies.set("arch_session", first)
        assert replayed.get("/api/modules").status_code == 401


class TestAChangingRequestMustComeFromTheDeploymentsOwnPage:
    """Acceptance 1.2: a required header and an exact Origin, on every state-changing session request."""

    @pytest.fixture
    def browser(self, tmp_path: Path):  # type: ignore[no-untyped-def]
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client()
        assert served.log_in(browser, "ada").status_code == 200
        return served, browser

    def test_without_the_request_header_it_is_refused(self, browser) -> None:  # type: ignore[no-untyped-def]
        served, client = browser

        refused = client.delete("/api/access/session", headers={"Origin": served.origin})

        assert refused.status_code == 403 and _reason(refused) == "request_header_required"
        assert client.get("/api/modules").status_code == 200, "the session was not ended by the refused request"

    @pytest.mark.parametrize(
        "origin",
        [
            "http://localhost:9000",      # another port on the same host
            "https://localhost:8000",     # another scheme
            "http://localhost",           # the default port is another port
            "http://evil.localhost:8000",
            "http://localhost:8000.evil.example",
            "null",
            "",
        ],
    )
    def test_from_any_other_origin_it_is_refused(self, browser, origin: str) -> None:  # type: ignore[no-untyped-def]
        served, client = browser

        refused = client.delete("/api/access/session", headers={REQUEST_HEADER: "1", "Origin": origin})

        assert refused.status_code == 403 and _reason(refused) == "origin_mismatch"
        assert client.get("/api/modules").status_code == 200

    def test_without_an_origin_it_is_refused(self, browser) -> None:  # type: ignore[no-untyped-def]
        _served, client = browser

        refused = client.delete("/api/access/session", headers={REQUEST_HEADER: "1"})

        assert refused.status_code == 403 and _reason(refused) == "origin_mismatch"

    def test_a_login_is_held_to_the_same_two_checks(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        body = {"login": "ada", "password": PASSWORD}

        no_header = served.client().post("/api/access/session", json=body, headers={"Origin": served.origin})
        elsewhere = served.client().post(
            "/api/access/session", json=body, headers={REQUEST_HEADER: "1", "Origin": "http://localhost:9000"},
        )

        assert (no_header.status_code, elsewhere.status_code) == (403, 403)

    def test_a_read_needs_neither(self, browser) -> None:  # type: ignore[no-untyped-def]
        _served, client = browser

        assert client.get("/api/modules").status_code == 200


class TestTheClientNetwork:
    """Acceptance 1.2c: logins and credentials from outside the configured ranges are refused."""

    _RANGES = ["10.20.0.0/16", "192.168.7.0/24"]

    @pytest.mark.parametrize("address", ["203.0.113.9", "10.20.1.5", "2001:db8::7"])
    def test_a_deployment_that_configures_no_range_accepts_every_address(self, tmp_path: Path, address: str) -> None:
        """[I-8] Client networks are the deployment's to configure; unset is no restriction at all."""
        served = serving_accounts(tmp_path)
        account(served.identity, "ada")
        browser = served.client(address=address)

        assert served.access.settings.client_networks == ()
        assert served.log_in(browser, "ada").status_code == 200
        assert browser.get("/api/modules").status_code == 200

    def test_a_login_from_outside_the_ranges_is_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, client_networks=self._RANGES)
        account(served.identity, "ada")

        inside = served.log_in(served.client(address="192.168.7.20"), "ada")
        outside = served.log_in(served.client(address="203.0.113.9"), "ada")

        assert inside.status_code == 200
        assert outside.status_code == 403 and _reason(outside) == "client_network"

    def test_a_session_carried_outside_the_ranges_is_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, client_networks=self._RANGES)
        account(served.identity, "ada")
        office = served.client(address="10.20.1.5")
        served.log_in(office, "ada")
        elsewhere = served.client(address="203.0.113.9")
        elsewhere.cookies.set("arch_session", office.cookies.get("arch_session"))

        assert elsewhere.get("/api/modules").status_code == 403

    @pytest.mark.verifies("REQ@1796315253.gTbxSyo")
    def test_a_forwarding_header_from_an_undeclared_peer_is_not_believed(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, client_networks=self._RANGES)
        account(served.identity, "ada")
        outsider = served.client(address="203.0.113.9")

        refused = outsider.post(
            "/api/access/session", json={"login": "ada", "password": PASSWORD},
            headers={**served.page_headers, "X-Forwarded-For": "10.20.1.5"},
        )

        assert refused.status_code == 403

    def test_behind_a_declared_proxy_the_reported_address_is_the_clients(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, client_networks=self._RANGES, trusted_proxies=["172.18.0.2"])
        through_proxy = served.client(address="172.18.0.2")

        state = through_proxy.get("/api/access/me", headers={"X-Forwarded-For": "10.20.1.5"})
        from_outside = through_proxy.get("/api/access/me", headers={"X-Forwarded-For": "203.0.113.9"})

        assert state.json()["client_address"] == "10.20.1.5"
        assert from_outside.status_code == 403

    def test_the_applications_own_files_are_served_to_anyone(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, client_networks=self._RANGES)

        assert served.client(address="203.0.113.9").get("/health").status_code == 200


class TestASingleUserBackendIsUnchanged:
    """Acceptance 1.8: `auth.mode: none` admits every request as the local user and asks for nothing."""

    @pytest.fixture
    def browser(self) -> TestClient:
        return TestClient(_build_app(), base_url=ORIGIN)

    def test_reads_and_the_documentation_need_no_login(self, browser: TestClient) -> None:
        assert browser.get("/api/modules").status_code == 200
        assert browser.get("/openapi.json").status_code == 200

    def test_the_access_state_names_the_local_owner(self, browser: TestClient) -> None:
        state = browser.get("/api/access/me").json()

        assert (state["mode"], state["authenticated"]) == ("none", True)
        assert state["principal"] == {
            "id": "local-user", "login": None, "display_name": None, "system_administrator": True,
            "credential": "implicit", "password_change_required": False, "profile": None,
        }

    def test_a_changing_request_needs_no_header_and_no_origin(self, browser: TestClient) -> None:
        assert browser.delete("/api/access/session").status_code == 204

    def test_there_is_nothing_to_log_in_to(self, browser: TestClient) -> None:
        refused = browser.post("/api/access/session", json={"login": "ada", "password": PASSWORD})

        assert refused.status_code == 409
        assert "set-cookie" not in refused.headers
