"""What the MCP authorization server accepts of a client it did not register: its metadata document.

A `client_id` that is an `https://` URL with a path names a document describing the client (Client ID
Metadata Documents). Whoever asks for an authorization chooses that address, before anybody has logged
in, so the fetch is made as something an attacker aimed:

* over HTTPS only, without following a redirect, with a bounded body;
* to a public address only, and to the very address that was checked: the name is resolved once, and the
  connection goes to what it resolved to, so a name that answers differently the second time reaches nothing;
* off nobody's time: it runs on the event loop without blocking it, and all of it — resolving, connecting,
  every byte — ends at one deadline, however slowly the other side answers;
* a few at a time, and seldom: an answer is kept for an hour and a refusal for a minute, in a store of
  bounded size, so asking again and again fetches nothing again.

A client that registers dynamically states its document in the request instead, before anybody has signed
in either, so both kinds are held to the same bounds on what a document may state (`oversized_field`), and to
the same deployment's choice of where a client may send the user's answer (`ClientAdmission`).
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx2
from mcp.shared.auth import OAuthClientInformationFull

from src.application.identity.oauth_grants import SCOPES
from src.config.auth_settings import AuthSettings

DOCUMENT_BYTES = 64 * 1024
#: How long one fetch may take from its first step to its last byte.
FETCH_SECONDS = 5.0
#: How long a client's document is used before it is fetched again, and how long a refusal stands.
DOCUMENT_SECONDS = 3600
REFUSAL_SECONDS = 60
#: Fetches running together; a request that would be one more is answered as a client that is not known.
FETCHES_AT_ONCE = 4
#: Answers and refusals kept; beyond it the oldest go.
KEPT_LIMIT = 256

#: The longest name a client is shown by, and the longest any other text of its document may be.
NAME_CHARS = 200
FIELD_CHARS = 2048
#: The most entries a list of a client's document may hold: its redirect addresses, its contacts.
LIST_ENTRIES = 10

FetchDocument = Callable[[str], Awaitable[bytes]]


class ClientDocumentRefused(Exception):
    """A client's metadata document could not be used; the message says why."""


def is_loopback(host: str | None) -> bool:
    if host is None:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def acceptable_redirect(uri: str) -> bool:
    """Whether a client may be sent back to `uri`: over HTTPS, or to the user's own machine."""
    parts = urlsplit(uri)
    if parts.fragment or not parts.hostname:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and is_loopback(parts.hostname))


@dataclass(frozen=True, slots=True)
class ClientAdmission:
    """Which clients this deployment's authorization server takes (`auth.mcp_oauth_dynamic_registration`,
    `auth.mcp_oauth_redirect_hosts`)."""

    #: Whether a client may register itself, rather than name itself by a metadata document.
    dynamic_registration: bool = True
    #: The hosts a client may be sent back to besides the user's own machine; empty: any host over HTTPS.
    redirect_hosts: frozenset[str] = frozenset()

    @classmethod
    def stated_by(cls, settings: AuthSettings) -> ClientAdmission:
        return cls(settings.mcp_oauth_dynamic_registration, frozenset(settings.mcp_oauth_redirect_hosts))

    def accepts_redirect(self, uri: str) -> bool:
        """Whether a client may be sent back to `uri`: acceptable at all, and to a host this deployment names
        where it names any."""
        host = (urlsplit(uri).hostname or "").lower()
        named = not self.redirect_hosts or is_loopback(host) or host in self.redirect_hosts
        return named and acceptable_redirect(uri)


def _oversized(name: str, value: object) -> bool:
    match value:
        case str():
            return len(value) > (NAME_CHARS if name == "client_name" else FIELD_CHARS)
        case list():
            return len(value) > LIST_ENTRIES or any(_oversized(name, item) for item in value)
        case dict():
            return len(value) > LIST_ENTRIES or any(
                len(key) > FIELD_CHARS or _oversized(key, item) for key, item in value.items()
            )
        case _:
            return False


def oversized_field(client: OAuthClientInformationFull) -> str | None:
    """The first field of a client's document that states more than this server keeps; None where none does."""
    stated = client.model_dump(mode="json", exclude_none=True)
    return next((name for name, value in stated.items() if _oversized(name, value)), None)


async def _public_address(host: str, port: int) -> str:
    """The one address the fetch connects to: what `host` resolves to, where all of it is public."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as unresolved:
        raise ClientDocumentRefused(f"{host} does not resolve") from unresolved
    resolved = sorted({str(info[4][0]) for info in found})
    if not resolved or not all(ipaddress.ip_address(address).is_global for address in resolved):
        raise ClientDocumentRefused(f"{host} is not a public address")
    return resolved[0]


async def _fetched(url: str, transport: httpx2.AsyncBaseTransport | None) -> bytes:
    parts = urlsplit(url)
    host, port = parts.hostname or "", parts.port or 443
    address = await _public_address(host, port)
    literal = f"[{address}]" if ":" in address else address
    query = f"?{parts.query}" if parts.query else ""
    # The connection goes to the address that was checked; the name is what the certificate is verified
    # for and what the server is asked for.
    pinned = f"https://{literal}:{port}{parts.path}{query}"
    asked = {"Host": parts.netloc.rpartition("@")[2]}
    async with (
        httpx2.AsyncClient(follow_redirects=False, timeout=FETCH_SECONDS, transport=transport) as client,
        client.stream("GET", pinned, headers=asked, extensions={"sni_hostname": host}) as answer,
    ):
        if answer.status_code != 200:
            raise ClientDocumentRefused(f"the document answered {answer.status_code}")
        body = b""
        async for chunk in answer.aiter_bytes():
            body += chunk
            if len(body) > DOCUMENT_BYTES:
                raise ClientDocumentRefused("the document is larger than 64 KB")
        return body


async def fetch_client_document(url: str, *, transport: httpx2.AsyncBaseTransport | None = None) -> bytes:
    """A client's metadata document, fetched as something an attacker chose the address of."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ClientDocumentRefused("a client metadata document is fetched over https only")
    try:
        async with asyncio.timeout(FETCH_SECONDS):
            return await _fetched(url, transport)
    except TimeoutError as slow:
        raise ClientDocumentRefused(f"the document did not arrive within {FETCH_SECONDS:g} s") from slow
    except httpx2.HTTPError as failed:
        raise ClientDocumentRefused(f"the document could not be fetched: {failed}") from failed


def client_from_document(
    client_id: str, body: bytes, admission: ClientAdmission = ClientAdmission(),
) -> OAuthClientInformationFull:
    """The client a metadata document describes, held to what this server accepts of one."""
    try:
        stated = json.loads(body)
    except ValueError as unreadable:
        raise ClientDocumentRefused("the document is not JSON") from unreadable
    if not isinstance(stated, dict) or stated.get("client_id") != client_id:
        raise ClientDocumentRefused("the document does not state the client_id it was fetched by")
    redirects = stated.get("redirect_uris")
    if not isinstance(redirects, list) or not redirects or not all(
        isinstance(uri, str) and admission.accepts_redirect(uri) for uri in redirects
    ):
        raise ClientDocumentRefused("redirect_uris must be https or loopback addresses this deployment accepts")
    if not isinstance(stated.get("client_name"), str) or not stated["client_name"].strip():
        raise ClientDocumentRefused("the document names no client_name")
    client = OAuthClientInformationFull(
        client_id=client_id, client_name=stated["client_name"].strip()[:NAME_CHARS], redirect_uris=redirects,
        token_endpoint_auth_method="none", grant_types=["authorization_code", "refresh_token"],
        scope=" ".join(SCOPES),
    )
    oversized = oversized_field(client)
    if oversized is not None:
        raise ClientDocumentRefused(f"the document states more {oversized} than this server keeps")
    return client


class ClientDocuments:
    """The clients that name themselves by a document, as this deployment knows them now.

    Used from the event loop only, so what it keeps needs no lock.
    """

    def __init__(
        self, fetch: FetchDocument = fetch_client_document, *, admission: ClientAdmission = ClientAdmission(),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._admission = admission
        self._clock = clock
        self._kept: dict[str, tuple[float, OAuthClientInformationFull | None]] = {}
        self._fetching = 0

    async def client(self, client_id: str) -> OAuthClientInformationFull | None:
        """The client `client_id` names, or None where its document cannot be used or cannot be asked for now."""
        kept = self._kept.get(client_id)
        if kept is not None and self._clock() - kept[0] < (DOCUMENT_SECONDS if kept[1] else REFUSAL_SECONDS):
            return kept[1]
        if self._fetching >= FETCHES_AT_ONCE:
            return None
        self._fetching += 1
        try:
            client: OAuthClientInformationFull | None = client_from_document(
                client_id, await self._fetch(client_id), self._admission,
            )
        except ClientDocumentRefused:
            client = None
        finally:
            self._fetching -= 1
        self._keep(client_id, client)
        return client

    def _keep(self, client_id: str, client: OAuthClientInformationFull | None) -> None:
        self._kept.pop(client_id, None)
        while len(self._kept) >= KEPT_LIMIT:
            self._kept.pop(next(iter(self._kept)))
        self._kept[client_id] = (self._clock(), client)
