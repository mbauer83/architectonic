"""Registering a client is open to anybody who reaches the authorization server, so what it writes is bounded.
[E4]

A registration reads a small body, states fields of bounded length, and adds to a bounded number of
clients; a client that never obtained a grant is removed an hour after it registered.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from mcp.server.auth.provider import RegistrationError
from mcp.shared.auth import OAuthClientInformationFull

from src.application.identity import oauth_clients
from src.application.identity.oauth_clients import (
    UNGRANTED_CLIENT_SECONDS,
    RegistrationsFull,
    register_client,
)
from src.application.identity.oauth_grants import SCOPE_READ, issue_code
from src.infrastructure.backend.mcp_oauth_routes import OAUTH_MAX_BODY_BYTES
from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer
from src.infrastructure.identity.oauth_client_documents import ClientDocumentRefused, client_from_document
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import NOW, account, identity_in

ORIGIN = "https://localhost:8443"
_REDIRECT = "http://127.0.0.1:7777/callback"


def _client(client_id: str = "client-1", **stated: object) -> OAuthClientInformationFull:
    return OAuthClientInformationFull.model_validate(
        {"client_id": client_id, "client_name": "Agent", "redirect_uris": [_REDIRECT], **stated},
    )


def _server(tmp_path: Path) -> McpAuthorizationServer:
    return McpAuthorizationServer(identity_in(tmp_path), issuer=ORIGIN, engagement=None)


def _registered(server: McpAuthorizationServer, client_id: str) -> bool:
    return asyncio.run(server.get_client(client_id)) is not None


class TestWhatOneClientMayState:
    def test_a_name_of_two_megabytes_is_refused_and_nothing_is_kept(self, tmp_path: Path) -> None:
        server = _server(tmp_path)

        with pytest.raises(RegistrationError) as refused:
            asyncio.run(server.register_client(_client(client_name="x" * (2 * 1024 * 1024))))

        assert refused.value.error == "invalid_client_metadata" and "client_name" in refused.value.error_description
        assert not _registered(server, "client-1")

    @pytest.mark.parametrize("stated", [
        {"client_uri": "https://client.example/" + "a" * 4096},
        {"redirect_uris": [f"http://127.0.0.1:{7000 + port}/callback" for port in range(11)]},
        {"contacts": ["someone@example.org"] * 11},
    ])
    def test_a_long_field_or_a_long_list_is_refused(self, tmp_path: Path, stated: dict[str, object]) -> None:
        with pytest.raises(RegistrationError):
            asyncio.run(_server(tmp_path).register_client(_client(**stated)))

    def test_an_ordinary_registration_is_kept(self, tmp_path: Path) -> None:
        server = _server(tmp_path)

        asyncio.run(server.register_client(_client(client_uri="https://client.example/")))

        assert _registered(server, "client-1")

    def test_a_metadata_document_is_held_to_the_same_bounds(self) -> None:
        client_id = "https://client.example/agent.json"
        document = json.dumps({
            "client_id": client_id, "client_name": "Agent",
            "redirect_uris": [f"http://127.0.0.1:{7000 + port}/callback" for port in range(11)],
        }).encode()

        with pytest.raises(ClientDocumentRefused):
            client_from_document(client_id, document)


class TestHowManyAreKept:
    def test_beyond_the_limit_a_new_client_is_refused_and_a_known_one_still_updated(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(oauth_clients, "REGISTERED_CLIENT_LIMIT", 3)
        identity = identity_in(tmp_path)
        for number in range(3):
            register_client(identity, f"client-{number}", "{}", now=NOW)

        with pytest.raises(RegistrationsFull):
            register_client(identity, "client-3", "{}", now=NOW)
        register_client(identity, "client-0", '{"again": true}', now=NOW)

        with identity.store.reading() as view:
            assert view.oauth_client_count() == 3 and view.oauth_client("client-3") is None

    def test_a_client_without_a_grant_is_removed_an_hour_after_it_registered(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        register_client(identity, "abandoned", "{}", now=NOW)
        register_client(identity, "recent", "{}", now=NOW + UNGRANTED_CLIENT_SECONDS - 10)

        register_client(identity, "next", "{}", now=NOW + UNGRANTED_CLIENT_SECONDS + 1)

        with identity.store.reading() as view:
            assert view.oauth_client("abandoned") is None
            assert view.oauth_client("recent") is not None and view.oauth_client("next") is not None

    def test_a_client_that_obtained_a_grant_is_kept(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        holder = account(identity, "ada")
        register_client(identity, "used", "{}", now=NOW)
        issue_code(
            identity, client_id="used", client_name="Agent", principal_id=holder.id, scopes=(SCOPE_READ,),
            resource=f"{ORIGIN}/mcp/read", code_challenge="c" * 43, redirect_uri=_REDIRECT,
            redirect_uri_provided_explicitly=True, now=NOW,
        )

        register_client(identity, "next", "{}", now=NOW + 10 * UNGRANTED_CLIENT_SECONDS)

        with identity.store.reading() as view:
            assert view.oauth_client("used") is not None


class TestWhatTheAddressesRead:
    @pytest.mark.parametrize("path", ["/register", "/token", "/revoke"])
    def test_a_body_larger_than_an_oauth_request_is_refused_unread(self, tmp_path: Path, path: str) -> None:
        served = serving_accounts(tmp_path, transport="https", public_origin=ORIGIN)

        answered = served.client().post(path, content=b"x" * (OAUTH_MAX_BODY_BYTES + 1))

        assert answered.status_code == 413
        assert answered.json()["detail"]["details"] == {"max_body_bytes": OAUTH_MAX_BODY_BYTES}

    def test_a_registration_over_http_is_refused_for_its_long_name(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, transport="https", public_origin=ORIGIN)

        answered = served.client().post(
            "/register", json={"client_name": "x" * 4096, "redirect_uris": [_REDIRECT]},
        )

        assert answered.status_code == 400 and answered.json()["error"] == "invalid_client_metadata"
