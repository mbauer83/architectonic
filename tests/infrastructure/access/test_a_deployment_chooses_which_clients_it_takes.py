"""A deployment chooses whether MCP clients may register themselves, and where a client may send an answer.
[E12]

A client registers without signing in and names itself and its redirect address as it likes, so it can pose
as a well-known agent and ask a signed-in person to approve it. `auth.mcp_oauth_dynamic_registration: false`
stops registration — and stops advertising it — while clients with a metadata document still connect;
`auth.mcp_oauth_redirect_hosts` holds every client's redirect to the named hosts and the user's own machine.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.config.auth_settings import AuthSettingsInvalid, auth_settings_from
from src.infrastructure.identity.oauth_client_documents import (
    ClientAdmission,
    ClientDocumentRefused,
    client_from_document,
)
from tests.support.access_fixtures import ServedAccounts, serving_accounts

ORIGIN = "https://localhost:8443"
_CLIENT_ID = "https://client.example/mcp-client.json"
_LOOPBACK = "http://127.0.0.1:7777/callback"
_DOCUMENT = json.dumps({"client_id": _CLIENT_ID, "client_name": "Example Agent", "redirect_uris": [_LOOPBACK]})
_SERVED = {"mode": "required", "transport": "https", "public_origin": ORIGIN}


def _served(tmp_path: Path, **auth: object) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=ORIGIN, client_documents={_CLIENT_ID: _DOCUMENT.encode()}, **auth,
    )


def _metadata(served: ServedAccounts) -> dict[str, object]:
    stated: dict[str, object] = served.client().get("/.well-known/oauth-authorization-server").json()
    return stated


def _register(served: ServedAccounts, redirect: str) -> int:
    return served.client().post("/register", json={"client_name": "Agent", "redirect_uris": [redirect]}).status_code


class TestTheSettings:
    def test_registration_is_open_and_any_https_host_taken_unless_stated(self) -> None:
        settings = auth_settings_from(_SERVED)

        assert settings.mcp_oauth_dynamic_registration is True and settings.mcp_oauth_redirect_hosts == ()

    def test_both_are_read_and_a_host_is_compared_in_lower_case(self) -> None:
        settings = auth_settings_from({
            **_SERVED, "mcp_oauth_dynamic_registration": False, "mcp_oauth_redirect_hosts": ["Agent.Example"],
        })

        assert ClientAdmission.stated_by(settings) == ClientAdmission(False, frozenset({"agent.example"}))

    @pytest.mark.parametrize("stated", [
        {"mcp_oauth_dynamic_registration": "no"}, {"mcp_oauth_redirect_hosts": "agent.example"},
    ])
    def test_a_value_it_cannot_act_on_is_refused(self, stated: dict[str, object]) -> None:
        with pytest.raises(AuthSettingsInvalid):
            auth_settings_from({**_SERVED, **stated})


class TestWithoutDynamicRegistration:
    def test_registration_is_neither_served_nor_advertised(self, tmp_path: Path) -> None:
        served = _served(tmp_path, mcp_oauth_dynamic_registration=False)

        assert "registration_endpoint" not in _metadata(served)
        assert _register(served, _LOOPBACK) in (404, 405)

    def test_a_client_with_a_metadata_document_is_still_asked_about(self, tmp_path: Path) -> None:
        served = _served(tmp_path, mcp_oauth_dynamic_registration=False)
        asked = {
            "response_type": "code", "client_id": _CLIENT_ID, "redirect_uri": _LOOPBACK, "state": "s",
            "resource": f"{ORIGIN}/mcp/read", "code_challenge": "c" * 43, "code_challenge_method": "S256",
        }

        started = served.client().get("/authorize", params=asked, follow_redirects=False)

        assert "/oauth/consent?request=" in started.headers.get("location", "")

    def test_with_it_registration_is_advertised(self, tmp_path: Path) -> None:
        served = _served(tmp_path)

        assert _metadata(served)["registration_endpoint"] == f"{ORIGIN}/register"
        assert _register(served, _LOOPBACK) == 201


class TestTheRedirectHosts:
    def test_a_registration_answering_elsewhere_is_refused(self, tmp_path: Path) -> None:
        served = _served(tmp_path, mcp_oauth_redirect_hosts=["agent.example"])

        assert _register(served, "https://attacker.example/cb") == 400
        assert _register(served, "https://agent.example/cb") == 201
        assert _register(served, _LOOPBACK) == 201

    def test_a_metadata_document_answering_elsewhere_is_refused(self) -> None:
        document = json.dumps({
            "client_id": _CLIENT_ID, "client_name": "Agent", "redirect_uris": ["https://attacker.example/cb"],
        }).encode()

        with pytest.raises(ClientDocumentRefused):
            client_from_document(_CLIENT_ID, document, ClientAdmission(redirect_hosts=frozenset({"agent.example"})))
        assert client_from_document(_CLIENT_ID, document).redirect_uris is not None
