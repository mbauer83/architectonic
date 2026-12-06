"""An MCP client obtains a token by OAuth, and the token is good for the one address it was issued for.
[8.2; C1, C2]

The client is the MCP SDK's own (`OAuthClientProvider`): it discovers the resource and the authorization
server from the 401, registers by a client metadata document or dynamically, runs the authorization code
flow with PKCE and a resource indicator, and checks `iss`. The browser's part — following the address the
client opens, and the user's answer on the consent view — is played by the test with a logged-in session.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthClientMetadata, OAuthToken

from src.application.identity.accounts import disable_account
from src.application.identity.oauth_grants import SCOPE_READ, SCOPE_WRITE, OAuthLifetimes, issue_code, redeem_code
from src.domain.clock import epoch_seconds
from src.infrastructure.backend.mcp_oauth_routes import is_an_oauth_address, oauth_routes
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

ORIGIN = "https://localhost:8443"
READ = f"{ORIGIN}/mcp/read"
WRITE = f"{ORIGIN}/mcp/write"
_CLIENT_ID = "https://client.example/mcp-client.json"
_REDIRECT = "http://127.0.0.1:7777/callback"
_DOCUMENT = json.dumps({
    "client_id": _CLIENT_ID, "client_name": "Example Agent", "redirect_uris": [_REDIRECT],
    "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"],
}).encode()


def _served(tmp_path: Path, **auth: object) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=ORIGIN, client_documents={_CLIENT_ID: _DOCUMENT}, **auth,
    )


def _logged_in(served: ServedAccounts, login: str = "ada", **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


class _Memory(TokenStorage):
    def __init__(self) -> None:
        self.tokens: OAuthToken | None = None
        self.client: OAuthClientInformationFull | None = None

    async def get_tokens(self) -> OAuthToken | None:
        return self.tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self.tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self.client = client_info


class _User:
    """The browser and the person in front of it: follows the address the client opens, reads the consent
    view's data, answers, and hands the client what the redirect back carries."""

    def __init__(self, served: ServedAccounts, browser: Any, *, approve: bool = True) -> None:
        self._served, self._browser, self._approve = served, browser, approve
        self.shown: dict[str, Any] = {}
        self.answer: dict[str, str] = {}

    async def open(self, authorization_url: str) -> None:
        opened = urlsplit(authorization_url)
        sent = self._browser.get(f"{opened.path}?{opened.query}", follow_redirects=False)
        assert sent.status_code in (302, 307), sent.text
        consent = urlsplit(sent.headers["location"])
        assert consent.path == "/oauth/consent"
        request_id = parse_qs(consent.query)["request"][0]
        self.shown = self._browser.get(f"/api/access/oauth/authorizations/{request_id}").json()
        answered = self._browser.put(
            f"/api/access/oauth/authorizations/{request_id}", json={"approved": self._approve},
            headers=self._served.page_headers,
        )
        assert answered.status_code == 200, answered.text
        back = urlsplit(answered.json()["redirect_to"])
        assert f"{back.scheme}://{back.netloc}{back.path}" == _REDIRECT
        self.answer = {name: values[0] for name, values in parse_qs(back.query).items()}

    async def callback(self) -> AuthorizationCodeResult:
        return AuthorizationCodeResult(
            code=self.answer.get("code", ""), state=self.answer.get("state"), iss=self.answer.get("iss"),
        )


def _client(served: ServedAccounts, user: _User, storage: _Memory, *, resource: str = READ, scope: str = SCOPE_READ,
            documented: bool = True) -> httpx2.AsyncClient:
    provider = OAuthClientProvider(
        server_url=resource,
        client_metadata=OAuthClientMetadata(
            client_name="Example Agent", redirect_uris=[_REDIRECT], scope=scope,  # type: ignore[list-item]
            grant_types=["authorization_code", "refresh_token"], token_endpoint_auth_method="none",
        ),
        storage=storage, redirect_handler=user.open, callback_handler=user.callback,
        client_metadata_url=_CLIENT_ID if documented else None,
    )
    return httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=served.app, raise_app_exceptions=False), base_url=ORIGIN, auth=provider,
    )


async def _reach(client: httpx2.AsyncClient, path: str = "/mcp/read") -> httpx2.Response:
    async with client:
        return await client.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})


def _flow(served: ServedAccounts, user: _User, **options: Any) -> tuple[httpx2.Response, _Memory]:
    storage = _Memory()
    path = urlsplit(options.get("resource", READ)).path
    return asyncio.run(_reach(_client(served, user, storage, **options), path)), storage


class TestAConformantClient:
    def test_it_completes_the_flow_with_a_client_metadata_document(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        user = _User(served, _logged_in(served))

        answered, storage = _flow(served, user)

        assert storage.tokens is not None and storage.tokens.access_token.startswith("arch_oat_")
        assert storage.tokens.refresh_token is not None
        assert answered.status_code not in (401, 403), "the token admits the client at the mount it is for"
        assert user.answer["iss"] == ORIGIN, "RFC 9207: the answer names who gave it"

    def test_the_user_is_shown_the_client_the_redirect_host_the_address_and_the_scopes(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        user = _User(served, _logged_in(served))

        _flow(served, user)

        assert user.shown == {
            "client_name": "Example Agent", "client_id": _CLIENT_ID, "redirect_host": "127.0.0.1:7777",
            "to_this_machine_only": True, "resource": READ, "scopes": [SCOPE_READ],
        }

    def test_it_completes_the_flow_by_dynamic_registration_too(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        user = _User(served, _logged_in(served))

        answered, storage = _flow(served, user, documented=False)

        assert storage.client is not None and storage.client.client_id != _CLIENT_ID
        assert answered.status_code not in (401, 403)

    def test_a_refusal_gives_the_client_no_token(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        user = _User(served, _logged_in(served), approve=False)

        with pytest.raises(Exception):  # noqa: B017, PT011 - the SDK client raises on the missing code
            _flow(served, user)

        assert (user.answer.get("error"), user.answer.get("iss")) == ("access_denied", ORIGIN)


def _token(served: ServedAccounts, browser: Any, *, resource: str = READ, scope: str = SCOPE_READ) -> OAuthToken:
    _, storage = _flow(served, _User(served, browser), resource=resource, scope=scope)
    assert storage.tokens is not None
    return storage.tokens


def _with(browserless: Any, token: str, path: str) -> Any:
    return browserless.post(
        path, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": f"Bearer {token}"},
    )


class TestWhatATokenIsGoodFor:
    def test_a_write_address_with_a_read_token_answers_insufficient_scope(self, tmp_path: Path) -> None:
        """[8.2] "a write on a read-scoped token answers insufficient_scope".

        A conformant client asks for the scopes the address challenges with, so it does not arrive here by
        itself; the token is what a user who approved reading only at the write address would have given."""
        served = _served(tmp_path)
        ada = account(served.identity, "ada")
        code = issue_code(
            served.identity, client_id=_CLIENT_ID, client_name="Client", principal_id=ada.id, scopes=(SCOPE_READ,),
            resource=WRITE,
            code_challenge="c" * 43, redirect_uri=_REDIRECT, redirect_uri_provided_explicitly=True,
            now=epoch_seconds(),
        )
        token = redeem_code(
            served.identity, code, client_id=_CLIENT_ID, lifetimes=OAuthLifetimes(), now=epoch_seconds(),
        )

        refused = _with(served.client(), token.access_token, "/mcp/write")

        assert refused.status_code == 403
        challenge = refused.headers["www-authenticate"]
        assert 'error="insufficient_scope"' in challenge
        assert f'scope="{SCOPE_READ} {SCOPE_WRITE}"' in challenge
        assert f'resource_metadata="{ORIGIN}/.well-known/oauth-protected-resource/mcp/write"' in challenge

    def test_a_client_at_the_write_address_asks_for_what_it_challenges_with_and_is_admitted(
        self, tmp_path: Path,
    ) -> None:
        served = _served(tmp_path)
        user = _User(served, _logged_in(served))

        _, storage = _flow(served, user, resource=WRITE, scope=SCOPE_READ)

        assert user.shown["scopes"] == [SCOPE_READ, SCOPE_WRITE], "the user is shown what is really asked"
        assert storage.tokens is not None and storage.tokens.scope == f"{SCOPE_READ} {SCOPE_WRITE}"

    def test_a_token_for_one_address_is_refused_at_another(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        token = _token(served, _logged_in(served), resource=READ)

        assert _with(served.client(), token.access_token, "/mcp/assurance-read").status_code == 401

    def test_it_is_no_credential_for_the_rest_surface(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        token = _token(served, _logged_in(served))

        answered = served.client().get("/api/entities", headers={"Authorization": f"Bearer {token.access_token}"})

        assert answered.status_code == 401

    def test_no_token_at_a_mount_is_told_where_to_get_one(self, tmp_path: Path) -> None:
        served = _served(tmp_path)

        refused = served.client().post("/mcp/read", json={})

        assert refused.status_code == 401
        assert refused.headers["www-authenticate"] == (
            f'Bearer resource_metadata="{ORIGIN}/.well-known/oauth-protected-resource/mcp/read", scope="{SCOPE_READ}"'
        )

    def test_disabling_the_account_ends_the_clients_token(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        browser = _logged_in(served)
        token = _token(served, browser)
        ada_id = browser.get("/api/access/me").json()["principal"]["id"]

        disable_account(served.identity, ada_id, now=NOW)

        assert _with(served.client(), token.access_token, "/mcp/read").status_code == 401


class TestTheAuthorizationServer:
    def test_its_metadata_states_what_the_specification_asks_a_client_to_look_for(self, tmp_path: Path) -> None:
        stated = _served(tmp_path).client().get("/.well-known/oauth-authorization-server").json()

        assert stated["issuer"] == ORIGIN, "compared as a string with `iss`: no slash added"
        assert stated["code_challenge_methods_supported"] == ["S256"]
        assert stated["client_id_metadata_document_supported"] is True
        assert stated["authorization_response_iss_parameter_supported"] is True
        assert "none" in stated["token_endpoint_auth_methods_supported"]

    def test_each_mount_names_this_deployment_as_its_authorization_server(self, tmp_path: Path) -> None:
        stated = _served(tmp_path).client().get("/.well-known/oauth-protected-resource/mcp/write").json()

        assert stated["resource"] == WRITE
        assert stated["authorization_servers"] == [ORIGIN]
        assert stated["scopes_supported"] == [SCOPE_READ, SCOPE_WRITE]

    def test_a_request_without_pkce_is_refused(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        asked = {
            "response_type": "code", "client_id": _CLIENT_ID, "redirect_uri": _REDIRECT, "resource": READ,
            "state": "s",
        }

        sent = _logged_in(served).get("/authorize", params=asked, follow_redirects=False)

        assert "code=" not in sent.headers.get("location", "")
        assert sent.status_code in (302, 400)

    def test_a_resource_that_is_not_one_of_this_deployments_addresses_is_refused(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        asked = {
            "response_type": "code", "client_id": _CLIENT_ID, "redirect_uri": _REDIRECT, "state": "s",
            "resource": "https://elsewhere.example/mcp", "code_challenge": "c" * 43, "code_challenge_method": "S256",
        }

        sent = _logged_in(served).get("/authorize", params=asked, follow_redirects=False)

        assert "/oauth/consent" not in sent.headers.get("location", "")

    def test_a_token_cannot_approve_a_client_for_its_owner(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        browser = _logged_in(served)
        pat = browser.post(
            "/api/access/tokens", json={"name": "t", "write": True}, headers=served.page_headers,
        ).json()["token"]
        asked = {
            "response_type": "code", "client_id": _CLIENT_ID, "redirect_uri": _REDIRECT, "state": "s",
            "resource": READ, "code_challenge": "c" * 43, "code_challenge_method": "S256",
        }
        consent = browser.get("/authorize", params=asked, follow_redirects=False).headers["location"]
        request_id = parse_qs(urlsplit(consent).query)["request"][0]

        refused = served.client().put(
            f"/api/access/oauth/authorizations/{request_id}", json={"approved": True},
            headers={"Authorization": f"Bearer {pat}"},
        )

        assert refused.status_code == 403


class TestWhereItIsReachedFrom:
    """A deployment that names its client networks is not signed in to from outside them, by a client either."""

    _OUTSIDE = "203.0.113.9"

    @pytest.mark.parametrize(("method", "path"), [
        ("GET", "/.well-known/oauth-authorization-server"),
        ("GET", "/.well-known/oauth-protected-resource/mcp/read"),
        ("GET", "/authorize"),
        ("POST", "/register"),
        ("POST", "/token"),
        ("POST", "/revoke"),
    ])
    def test_its_addresses_are_refused_outside_the_client_networks(
        self, tmp_path: Path, method: str, path: str,
    ) -> None:
        served = _served(tmp_path, client_networks=["10.20.0.0/16"])

        inside = served.client().request(method, path)
        outside = served.client(address=self._OUTSIDE).request(method, path)

        assert inside.status_code != 403, "from inside, the authorization server answers by its own rules"
        assert outside.status_code == 403
        assert outside.json()["detail"]["details"]["reason_code"] == "client_network"

    def test_every_address_it_is_mounted_at_is_known_as_one_of_its_own(self, tmp_path: Path) -> None:
        served = _served(tmp_path)
        assert served.access.oauth is not None

        mounted = [route.path.replace("{engagement:str}", "one") for route in oauth_routes(served.access.oauth)]

        assert mounted and all(is_an_oauth_address(path) for path in mounted), mounted

    def test_without_client_networks_they_answer_any_address(self, tmp_path: Path) -> None:
        served = _served(tmp_path)

        assert served.client(address=self._OUTSIDE).get("/.well-known/oauth-authorization-server").status_code == 200


def _states_oauth_metadata(answered: Any) -> bool:
    """Whether an answer is an authorization server's or a protected resource's metadata document."""
    try:
        stated = answered.json()
    except ValueError:
        return False
    return isinstance(stated, dict) and bool(
        {"issuer", "authorization_endpoint", "token_endpoint", "authorization_servers"} & stated.keys()
    )


class TestWhereItIsNotServed:
    def test_over_plain_http_there_is_no_authorization_server_and_tokens_are_personal(self, tmp_path: Path) -> None:
        """[8.2] Only with HTTPS."""
        served = serving_accounts(tmp_path)
        browser = served.client()

        for path in (
            "/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource/mcp/read", "/authorize",
        ):
            answered = browser.get(path, follow_redirects=False)
            # Whatever answers — the application's page where the GUI is built, its "not built" answer
            # where it is not — it is no authorization server's: it states no metadata and sends nobody on.
            assert not _states_oauth_metadata(answered), path
            assert "location" not in answered.headers, path
        assert browser.post("/token", data={"grant_type": "authorization_code"}).status_code in (404, 405)
        assert browser.post("/register", json={"redirect_uris": [_REDIRECT]}).status_code in (404, 405)
        assert browser.post("/mcp/read", json={}).headers["www-authenticate"] == "Bearer"


class TestATokenUnderAnEngagement:
    """[4b.1a] An engagement is part of the address a token is issued for, as the mount is."""

    OTHER = "ENG-B"

    def _serving_two(self, tmp_path: Path) -> tuple[ServedAccounts, Any]:
        from src.application.access.default_policies import READER
        from src.application.access.grants import Grant
        from src.application.identity.roles import assign_role
        from src.domain.identity.grant_scope import GrantScope
        from src.infrastructure.rest.routers import _served as engagements
        from tests.support.access_fixtures import ENGAGEMENT

        served = _served(tmp_path)
        for name in (ENGAGEMENT, self.OTHER):
            engagements.serve(
                engagements.ServedEngagement(name, None, tmp_path / name), beside_the_others=True,  # type: ignore[arg-type]
            )
        ada = account(served.identity, "ada")
        assign_role(served.identity, Grant("account", ada.id, READER, GrantScope(self.OTHER)), actor="t", now=NOW)
        browser = served.client()
        assert served.log_in(browser, "ada").status_code == 200
        return served, browser

    def test_a_client_at_an_engagements_mount_is_told_where_that_resource_is_described(self, tmp_path: Path) -> None:
        served, _browser = self._serving_two(tmp_path)

        refused = served.client().post(f"/e/{self.OTHER}/mcp/read", json={})
        described = served.client().get(f"/.well-known/oauth-protected-resource/e/{self.OTHER}/mcp/read").json()

        metadata = f"{ORIGIN}/.well-known/oauth-protected-resource/e/{self.OTHER}/mcp/read"
        assert refused.status_code == 401
        assert refused.headers["www-authenticate"] == f'Bearer resource_metadata="{metadata}", scope="{SCOPE_READ}"'
        assert described["resource"] == f"{ORIGIN}/e/{self.OTHER}/mcp/read"
        assert described["authorization_servers"] == [ORIGIN]

    def test_the_flow_completes_for_an_engagements_mount_and_the_token_is_good_there(self, tmp_path: Path) -> None:
        served, browser = self._serving_two(tmp_path)
        there = f"{ORIGIN}/e/{self.OTHER}/mcp/read"

        answered, storage = _flow(served, _User(served, browser), resource=there)

        # The client's second attempt carried the token it was issued, and was admitted with it.
        assert answered.status_code != 401 and storage.tokens is not None

    def test_a_token_for_one_engagements_mount_is_refused_at_anothers_and_at_the_plain_one(
        self, tmp_path: Path,
    ) -> None:
        from tests.support.access_fixtures import ENGAGEMENT

        served, browser = self._serving_two(tmp_path)
        token = _token(served, browser, resource=f"{ORIGIN}/e/{self.OTHER}/mcp/read").access_token

        assert _with(served.client(), token, f"/e/{ENGAGEMENT}/mcp/read").status_code == 401
        assert _with(served.client(), token, "/mcp/read").status_code == 401
        assert _with(served.client(), token, f"/e/{self.OTHER}/mcp/assurance-read").status_code == 401

    def test_a_token_for_the_plain_mount_is_refused_under_an_engagement(self, tmp_path: Path) -> None:
        served, browser = self._serving_two(tmp_path)
        token = _token(served, browser, resource=READ).access_token

        assert _with(served.client(), token, f"/e/{self.OTHER}/mcp/read").status_code == 401

    def test_a_resource_that_is_no_mount_under_an_engagement_is_refused(self, tmp_path: Path) -> None:
        served = _served(tmp_path)

        assert served.access.oauth is not None
        assert served.access.oauth.is_a_resource(f"{ORIGIN}/e/{self.OTHER}/mcp/read")
        assert not served.access.oauth.is_a_resource(f"{ORIGIN}/e/{self.OTHER}/api/entities")
        assert not served.access.oauth.is_a_resource(f"{ORIGIN}/e/../mcp/read")
        assert not served.access.oauth.is_a_resource(f"https://elsewhere.example/e/{self.OTHER}/mcp/read")
        assert not served.access.oauth.is_a_resource(f"{ORIGIN}/e/{self.OTHER}/mcp/read/extra")
