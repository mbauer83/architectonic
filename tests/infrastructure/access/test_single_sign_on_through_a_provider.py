"""Logging in through an OpenID Connect provider, against a provider that answers in-process. [8.1; C17]

The client under test is the product's: Authlib behind `SingleSignOn`, the two routes, the session cookie.
The provider is `tests/support/identity_provider.py`.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from src.application.identity.accounts import create_group
from src.application.identity.system_administrators import groups_of
from src.domain.identity.principal import PrincipalId
from tests.support.access_fixtures import ORIGIN, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.identity_provider import CLIENT_ID, CLIENT_SECRET, ISSUER, TestProvider

_LOGIN = "/api/access/sso/login"


def _served(tmp_path: Path, provider: TestProvider, **auth: object) -> ServedAccounts:
    return serving_accounts(tmp_path, provider=provider, **auth)


def _onward(page: Any) -> str:
    """Where the page a single sign-on address answered takes the browser."""
    assert page.status_code == 200, page.text
    found = re.search(r'http-equiv="refresh" content="0;url=([^"]+)"', page.text)
    assert found is not None, page.text
    return html.unescape(found.group(1))


def _to_the_provider(browser: Any, next_path: str | None = None) -> str:
    return _onward(browser.get(_LOGIN, params={"next": next_path} if next_path else None))


def _back(browser: Any, provider: TestProvider, **answer: Any) -> Any:
    """The whole round trip: to the provider, logged in there, and back to the deployment."""
    return browser.get(provider.authorize(_to_the_provider(browser, answer.pop("next_path", None)), **answer))


def _me(browser: Any) -> dict[str, Any]:
    state: dict[str, Any] = browser.get("/api/access/me").json()
    return state


class TestTheRoundTrip:
    def test_the_browser_is_sent_to_the_provider_with_pkce_a_nonce_and_this_deployments_callback(
        self, tmp_path: Path,
    ) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        asked = {name: values[0] for name, values in parse_qs(urlsplit(_to_the_provider(browser)).query).items()}

        assert asked["client_id"] == CLIENT_ID
        assert asked["redirect_uri"] == f"{ORIGIN}/api/access/sso/callback"
        assert asked["code_challenge_method"] == "S256" and len(asked["code_challenge"]) >= 43
        assert asked["nonce"] and asked["state"]
        assert "openid" in asked["scope"].split()

    def test_a_login_at_the_provider_is_a_session_here(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = _back(browser, provider, preferred_username="ada", email="ada@example.org", name="Ada L.")

        assert landed.status_code == 200
        state = _me(browser)
        assert state["authenticated"] is True
        assert (state["principal"]["login"], state["principal"]["display_name"]) == ("ada", "Ada L.")
        assert provider.token_requests[0].get("client_secret", CLIENT_SECRET) == CLIENT_SECRET

    def test_the_browser_is_taken_on_by_a_page_not_a_redirect_so_the_strict_cookie_goes_with_it(
        self, tmp_path: Path,
    ) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = browser.get(provider.authorize(_to_the_provider(browser, "/entities?domain=application")))

        assert _onward(landed) == "/entities?domain=application"
        assert "SameSite=Strict" in landed.headers["set-cookie"]

    def test_where_to_go_afterwards_is_a_path_of_this_deployment_or_its_start_page(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = _back(browser, provider, next_path="//evil.example/steal")

        assert _onward(landed) == "/"

    def test_nothing_the_provider_issued_reaches_the_browser(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = _back(browser, provider)

        assert "eyJ" not in landed.text, "no token in the page"
        assert all("eyJ" not in value for value in landed.headers.get_list("set-cookie"))

    def test_the_access_state_offers_single_sign_on_before_anyone_is_logged_in(self, tmp_path: Path) -> None:
        with_one = _served(tmp_path / "a", TestProvider()).client()
        without = serving_accounts(tmp_path / "b").client()

        assert _me(with_one)["sso"] == {"label": "Single sign-on", "password_login_for_everyone": True}
        assert _me(without)["sso"] is None
        assert without.get(_LOGIN).status_code == 409


class TestGroups:
    def test_a_login_maps_the_providers_groups_to_local_groups(self, tmp_path: Path) -> None:
        """[8.1] "a login against a test IdP maps groups"."""
        provider = TestProvider()
        served = _served(tmp_path, provider, oidc_group_mapping={"architects": "modellers"})
        modellers = create_group(served.identity, name="modellers", scope="deployment")
        browser = served.client()

        _back(browser, provider, groups=["architects", "everyone"])

        principal_id = PrincipalId(_me(browser)["principal"]["id"])
        with served.identity.store.reading() as view:
            assert groups_of(view, principal_id, NOW) == {modellers.id}

    def test_a_claim_under_another_name_is_read_where_the_deployment_says(self, tmp_path: Path) -> None:
        provider = TestProvider()
        served = _served(
            tmp_path, provider, oidc_groups_claim="roles", oidc_group_mapping={"architects": "modellers"},
        )
        modellers = create_group(served.identity, name="modellers", scope="deployment")
        browser = served.client()

        _back(browser, provider, roles=["architects"], groups=["ignored"])

        principal_id = PrincipalId(_me(browser)["principal"]["id"])
        with served.identity.store.reading() as view:
            assert groups_of(view, principal_id, NOW) == {modellers.id}


def _refused(browser: Any, landed: Any) -> bool:
    return "url=/login?sso=refused" in landed.text and _me(browser)["authenticated"] is False


class TestWhatIsNotAccepted:
    def test_an_id_token_three_minutes_past_its_validity_is_refused(self, tmp_path: Path) -> None:
        """[8.1] The leeway is two minutes at most."""
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = _back(browser, provider, expired_for=180)

        assert _refused(browser, landed)

    def test_one_a_minute_past_it_is_within_the_leeway(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        _back(browser, provider, expired_for=60)

        assert _me(browser)["authenticated"] is True

    def test_and_is_refused_where_the_deployment_allows_less(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider, oidc_leeway_seconds=30).client()

        landed = _back(browser, provider, expired_for=60)

        assert _refused(browser, landed)

    @pytest.mark.parametrize(
        "wrong", [{"nonce": "another-attempts-nonce"}, {"audience": "another-client"}, {"issuer": "https://evil.test"}],
    )
    def test_an_id_token_for_another_attempt_client_or_issuer_is_refused(
        self, tmp_path: Path, wrong: dict[str, str],
    ) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()

        landed = _back(browser, provider, **wrong)

        assert _refused(browser, landed)

    def test_the_answer_is_accepted_only_in_the_browser_that_started_the_attempt(self, tmp_path: Path) -> None:
        """Otherwise an attacker could finish their own login in a victim's browser, or the reverse."""
        provider = TestProvider()
        served = _served(tmp_path, provider)
        started, another = served.client(), served.client()

        answer = provider.authorize(_to_the_provider(started))
        landed = another.get(answer)

        assert _refused(another, landed)

    def test_an_answer_is_accepted_once(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()
        answer = provider.authorize(_to_the_provider(browser))
        browser.get(answer)
        browser.delete("/api/access/session", headers={"X-Arch-Request": "1", "Origin": ORIGIN})

        again = browser.get(answer)

        assert _refused(browser, again)

    def test_a_state_the_deployment_never_sent_is_refused(self, tmp_path: Path) -> None:
        provider = TestProvider()
        browser = _served(tmp_path, provider).client()
        answer = provider.authorize(_to_the_provider(browser))

        landed = browser.get(answer.replace("state=", "state=x"))

        assert _refused(browser, landed)


class TestWhenTheProviderIsDown:
    """[8.1] "the break-glass administrator logs in with OIDC down"."""

    def test_the_break_glass_owner_logs_in_with_a_password_and_nobody_else_does(self, tmp_path: Path) -> None:
        provider = TestProvider(down=True)
        served = _served(tmp_path, provider, password_login="break_glass", break_glass_logins=["owner"])
        account(served.identity, "owner", administrator=True)
        account(served.identity, "ada")
        owner, ada = served.client(), served.client()

        assert served.log_in(owner, "owner").status_code == 200
        assert served.log_in(ada, "ada").status_code == 401
        assert _me(owner)["principal"]["system_administrator"] is True
        assert _me(ada)["sso"]["password_login_for_everyone"] is False

    def test_starting_a_single_sign_on_then_lands_on_the_login_page_saying_so(self, tmp_path: Path) -> None:
        browser = _served(tmp_path, TestProvider(down=True)).client()

        assert _onward(browser.get(_LOGIN)) == "/login?sso=refused"


class TestWhatAnOwnerSees:
    def test_the_provider_in_use_and_the_clock_offset(self, tmp_path: Path) -> None:
        provider = TestProvider(clock_ahead=95.0)
        served = _served(tmp_path, provider)
        account(served.identity, "owner", administrator=True)
        owner = served.client()
        served.log_in(owner, "owner")

        shown = owner.get("/admin/api/access/sso").json()

        assert (shown["configured"], shown["issuer"], shown["leeway_seconds"]) == (True, ISSUER, 120)
        assert -97.0 < shown["clock_offset_seconds"] < -93.0, "this server's clock is that far behind"

    def test_nobody_else_reads_it(self, tmp_path: Path) -> None:
        served = _served(tmp_path, TestProvider())
        account(served.identity, "ada")
        ada = served.client()
        served.log_in(ada, "ada")

        assert ada.get("/admin/api/access/sso").status_code == 403
