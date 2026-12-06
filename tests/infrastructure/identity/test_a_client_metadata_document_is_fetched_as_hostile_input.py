"""A client names itself by a URL the authorization server fetches — an address an attacker chose. [8.2]"""

from __future__ import annotations

import asyncio
import json
import socket

import httpx2
import pytest

from src.infrastructure.identity import oauth_client_documents as documents
from src.infrastructure.identity.oauth_client_documents import (
    ClientDocumentRefused,
    ClientDocuments,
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


def _resolving_to(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
    def resolve(_host: str, port: int, *_rest: object, **_named: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (address, port)) for address in addresses]

    monkeypatch.setattr(socket, "getaddrinfo", resolve)


class TestTheFetch:
    """The address is the client's to choose, so the fetch must not be usable to reach this deployment's
    own network, nor to take this deployment's time."""

    def test_cleartext_is_never_fetched(self) -> None:
        with pytest.raises(ClientDocumentRefused, match="https only"):
            asyncio.run(fetch_client_document("http://client.example/mcp-client.json"))

    @pytest.mark.parametrize("address", ["127.0.0.1", "10.20.30.40", "192.168.1.10", "169.254.169.254", "172.18.0.2"])
    def test_a_name_that_resolves_inside_is_not_fetched(self, monkeypatch: pytest.MonkeyPatch, address: str) -> None:
        _resolving_to(monkeypatch, address)

        with pytest.raises(ClientDocumentRefused, match="not a public address"):
            asyncio.run(fetch_client_document(_ID))

    def test_nor_one_that_resolves_both_outside_and_inside(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _resolving_to(monkeypatch, "93.184.216.34", "10.0.0.7")

        with pytest.raises(ClientDocumentRefused, match="not a public address"):
            asyncio.run(fetch_client_document(_ID))

    def test_the_connection_goes_to_the_address_that_was_checked_and_asks_for_the_name(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Resolved once: a name that would answer with an inside address the second time is never asked twice."""
        _resolving_to(monkeypatch, "93.184.216.34")
        asked: list[httpx2.Request] = []

        def served(request: httpx2.Request) -> httpx2.Response:
            asked.append(request)
            return httpx2.Response(200, content=_document())

        body = asyncio.run(fetch_client_document(_ID, transport=httpx2.MockTransport(served)))

        assert body == _document()
        assert (asked[0].url.host, asked[0].url.path) == ("93.184.216.34", "/mcp-client.json")
        assert asked[0].headers["host"] == "client.example"
        assert asked[0].extensions["sni_hostname"] == "client.example", "the certificate is verified for the name"

    def test_a_redirect_is_not_followed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _resolving_to(monkeypatch, "93.184.216.34")
        elsewhere = httpx2.MockTransport(lambda _: httpx2.Response(302, headers={"location": "https://10.0.0.7/x"}))

        with pytest.raises(ClientDocumentRefused, match="302"):
            asyncio.run(fetch_client_document(_ID, transport=elsewhere))

    def test_a_document_that_arrives_too_slowly_is_given_up_at_the_one_deadline(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Each piece arrives well inside any per-read timeout; only a deadline over the whole fetch ends it."""
        _resolving_to(monkeypatch, "93.184.216.34")
        monkeypatch.setattr(documents, "FETCH_SECONDS", 0.3)

        class Dripping(httpx2.AsyncByteStream):
            async def __aiter__(self):  # type: ignore[no-untyped-def]
                for _ in range(200):
                    await asyncio.sleep(0.05)
                    yield b" "

        dripping = httpx2.MockTransport(lambda _: httpx2.Response(200, stream=Dripping()))

        async def fetched_beside_a_ticking_loop() -> tuple[float, float]:
            longest, last = 0.0, asyncio.get_running_loop().time()

            async def tick() -> None:
                nonlocal longest, last
                while True:
                    await asyncio.sleep(0.01)
                    now = asyncio.get_running_loop().time()
                    longest, last = max(longest, now - last), now

            ticking = asyncio.create_task(tick())
            began = asyncio.get_running_loop().time()
            with pytest.raises(ClientDocumentRefused, match="did not arrive"):
                await fetch_client_document(_ID, transport=dripping)
            ticking.cancel()
            return asyncio.get_running_loop().time() - began, longest

        took, longest_pause = asyncio.run(fetched_beside_a_ticking_loop())

        assert took < 2.0, "the fetch outlived its deadline"
        assert longest_pause < 0.25, "the event loop stood still while the document was fetched"


class TestWhatIsKept:
    """Anybody may name a document, as often as they like: asking again must not fetch again."""

    def _documents(self, fetch, clock=lambda: 0.0) -> ClientDocuments:  # type: ignore[no-untyped-def]
        return ClientDocuments(fetch, clock=clock)

    def test_a_refusal_stands_for_a_minute_and_an_answer_for_an_hour(self) -> None:
        now, fetched = [0.0], list[str]()

        async def fetch(url: str) -> bytes:
            fetched.append(url)
            if url.endswith("refused.json"):
                raise ClientDocumentRefused("not served")
            return _document()

        kept = self._documents(fetch, lambda: now[0])
        refused = "https://client.example/refused.json"

        async def asked() -> None:
            assert await kept.client(refused) is None
            assert await kept.client(refused) is None
            assert (await kept.client(_ID)).client_name == "Example Agent"  # type: ignore[union-attr]
            assert await kept.client(_ID) is not None
            assert fetched == [refused, _ID]
            now[0] = 61.0
            await kept.client(refused)
            await kept.client(_ID)
            assert fetched == [refused, _ID, refused]
            now[0] = 3601.0
            await kept.client(_ID)
            assert fetched == [refused, _ID, refused, _ID]

        asyncio.run(asked())

    def test_no_more_is_kept_than_the_limit_however_many_are_named(self) -> None:
        async def fetch(_url: str) -> bytes:
            raise ClientDocumentRefused("not served")

        kept = self._documents(fetch)

        async def asked() -> None:
            for number in range(documents.KEPT_LIMIT + 50):
                await kept.client(f"https://client.example/{number}.json")

        asyncio.run(asked())

        assert len(kept._kept) == documents.KEPT_LIMIT  # noqa: SLF001 - the bound is the point

    def test_only_a_few_are_fetched_at_once_and_one_more_is_answered_as_unknown(self) -> None:
        async def asked() -> tuple[int, list[object]]:
            running = peak = 0
            release = asyncio.Event()

            async def fetch(_url: str) -> bytes:
                nonlocal running, peak
                running += 1
                peak = max(peak, running)
                await release.wait()
                running -= 1
                return _document()

            kept = self._documents(fetch)
            waiting = [
                asyncio.create_task(kept.client(f"https://client.example/{number}.json"))
                for number in range(documents.FETCHES_AT_ONCE)
            ]
            await asyncio.sleep(0)
            one_more = await asyncio.wait_for(kept.client("https://client.example/one-more.json"), 2.0)
            release.set()
            await asyncio.gather(*waiting)
            return peak, [one_more]

        peak, answers = asyncio.run(asked())

        assert peak == documents.FETCHES_AT_ONCE
        assert answers == [None]
