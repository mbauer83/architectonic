"""A client names itself by a URL the authorization server fetches — an address an attacker chose. [8.2]"""

from __future__ import annotations

import json
import socket

import pytest

from src.infrastructure.identity.mcp_oauth import (
    ClientDocumentRefused,
    acceptable_redirect,
    client_from_document,
    fetch_client_document,
)

_ID = "https://client.example/mcp-client.json"


def _document(**over: object) -> bytes:
    stated = {"client_id": _ID, "client_name": "Example Agent", "redirect_uris": ["http://127.0.0.1:7777/cb"]}
    return json.dumps({**stated, **over}).encode()


class TestTheDocument:
    def test_a_well_formed_one_is_a_public_client_with_every_scope_as_its_ceiling(self) -> None:
        client = client_from_document(_ID, _document())

        assert (client.client_id, client.client_name) == (_ID, "Example Agent")
        assert client.token_endpoint_auth_method == "none"
        assert client.client_secret is None

    def test_it_must_state_the_address_it_was_fetched_by(self) -> None:
        with pytest.raises(ClientDocumentRefused, match="client_id"):
            client_from_document(_ID, _document(client_id="https://client.example/other.json"))

    @pytest.mark.parametrize("redirects", [
        [], ["http://attacker.example/cb"], ["https://ok.example/cb", "http://10.0.0.5/cb"], "http://127.0.0.1/cb",
        ["javascript:alert(1)"], ["https://ok.example/cb#fragment"],
    ])
    def test_its_redirects_are_https_or_this_machine(self, redirects: object) -> None:
        with pytest.raises(ClientDocumentRefused, match="redirect_uris"):
            client_from_document(_ID, _document(redirect_uris=redirects))

    def test_it_names_the_client(self) -> None:
        with pytest.raises(ClientDocumentRefused, match="client_name"):
            client_from_document(_ID, _document(client_name=" "))

    def test_what_is_not_json_is_refused(self) -> None:
        with pytest.raises(ClientDocumentRefused, match="JSON"):
            client_from_document(_ID, b"<html>")


class TestRedirects:
    @pytest.mark.parametrize("uri", [
        "https://app.example/callback", "http://127.0.0.1:3000/callback", "http://localhost:3000/callback",
        "http://[::1]:3000/callback",
    ])
    def test_https_and_loopback_are_accepted(self, uri: str) -> None:
        assert acceptable_redirect(uri)

    @pytest.mark.parametrize("uri", [
        "http://app.example/callback", "http://192.168.1.4/callback", "ftp://app.example/x", "custom-scheme://x",
        "https:///nohost",
    ])
    def test_cleartext_to_another_machine_and_other_schemes_are_not(self, uri: str) -> None:
        assert not acceptable_redirect(uri)


class TestTheFetch:
    """The address is the client's to choose, so the fetch must not be usable to reach this deployment's
    own network."""

    def _resolving_to(self, monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
        def resolve(_host: str, port: int, *_rest: object) -> list[tuple[object, ...]]:
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, port)) for address in addresses]

        monkeypatch.setattr(socket, "getaddrinfo", resolve)

    def test_cleartext_is_never_fetched(self) -> None:
        with pytest.raises(ClientDocumentRefused, match="https only"):
            fetch_client_document("http://client.example/mcp-client.json")

    @pytest.mark.parametrize("address", ["127.0.0.1", "10.20.30.40", "192.168.1.10", "169.254.169.254", "172.18.0.2"])
    def test_a_name_that_resolves_inside_is_not_fetched(self, monkeypatch: pytest.MonkeyPatch, address: str) -> None:
        self._resolving_to(monkeypatch, address)

        with pytest.raises(ClientDocumentRefused, match="not a public address"):
            fetch_client_document(_ID)

    def test_nor_one_that_resolves_both_outside_and_inside(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._resolving_to(monkeypatch, "93.184.216.34", "10.0.0.7")

        with pytest.raises(ClientDocumentRefused, match="not a public address"):
            fetch_client_document(_ID)
