"""The MCP authorization server: what the SDK's OAuth endpoints ask of this deployment.

The endpoints, their parameter handling, client authentication and the PKCE comparison are the MCP SDK's
(`mcp.server.auth`). This module is the provider behind them: which clients exist, what an authorization
request becomes, and what a code or a refresh token is exchanged for. The grants themselves — their
bounds, single use and rotation — are `application.identity.oauth_grants`.

Three things the 2026-07-28 revision of the MCP authorization specification asks for and the SDK's
provider protocol leaves to the implementer are here:

* **Client ID Metadata Documents.** A `client_id` that is an `https://` URL with a path names a document
  describing the client. It is fetched once an hour at most, over HTTPS only, without following
  redirects, from a public address only, and must state the same `client_id`.
* **`iss` in the authorization response** (RFC 9207), so a client talking to several authorization
  servers can tell whose answer it holds.
* **The user's approval is this product's own page.** `authorize` stores the request and sends the browser
  to the application's consent view; logging in there is the product's login, a provider's included.

A token is issued for one resource — one MCP mount of this deployment — and each mount states the scopes
it needs, so a token is refused at a mount it was not issued for and challenged where it lacks a scope.
"""

from __future__ import annotations

import ipaddress
import json
import re
import secrets
import socket
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx2
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    IdentityAssertionParams,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from src.application.identity import oauth_grants as grants
from src.application.identity.context import Identity
from src.application.identity.oauth_grants import (
    SCOPE_ASSURANCE,
    SCOPE_READ,
    SCOPE_WRITE,
    SCOPES,
    GrantRefused,
    OAuthAccess,
    OAuthLifetimes,
)
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import PrincipalId

#: The application's view where a logged-in user approves or refuses a client's request.
CONSENT_PATH = "/oauth/consent"
PENDING_SECONDS = 600
_PENDING_LIMIT = 2000
_DOCUMENT_BYTES = 64 * 1024
_DOCUMENT_SECONDS = 3600

#: The scopes each MCP mount needs, by its path. A token is issued for one of these addresses.
MOUNT_SCOPES: Mapping[str, tuple[str, ...]] = {
    "/mcp/read": (SCOPE_READ,),
    "/mcp/write": (SCOPE_READ, SCOPE_WRITE),
    "/mcp/assurance-read": (SCOPE_READ, SCOPE_ASSURANCE),
    "/mcp/assurance-write": (SCOPE_READ, SCOPE_WRITE, SCOPE_ASSURANCE),
}


class ClientDocumentRefused(Exception):
    """A client's metadata document could not be used; the message says why."""


#: A resource below the issuer: optionally an engagement, then a mount.
_RESOURCE = re.compile(r"(?:/e/[A-Za-z0-9][A-Za-z0-9._-]{0,63})?(?P<mount>/mcp/[a-z-]+)")


def engagement_path(engagement: str | None) -> str:
    """What the addresses of `engagement` begin with; nothing for none."""
    return f"/e/{engagement}" if engagement else ""


def _is_loopback(host: str | None) -> bool:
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
    return parts.scheme == "https" or (parts.scheme == "http" and _is_loopback(parts.hostname))


def fetch_client_document(url: str) -> bytes:
    """A client's metadata document, fetched as something an attacker chose the address of.

    HTTPS only; the host must resolve to public addresses only, so the fetch cannot be aimed at this
    deployment's own network; no redirect is followed; the body is bounded.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ClientDocumentRefused("a client metadata document is fetched over https only")
    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(parts.hostname, parts.port or 443)}
    except OSError as unresolved:
        raise ClientDocumentRefused(f"{parts.hostname} does not resolve") from unresolved
    if not resolved or not all(ipaddress.ip_address(address).is_global for address in resolved):
        raise ClientDocumentRefused(f"{parts.hostname} is not a public address")
    try:
        with httpx2.Client(follow_redirects=False, timeout=5.0) as client, client.stream("GET", url) as answer:
            if answer.status_code != 200:
                raise ClientDocumentRefused(f"the document answered {answer.status_code}")
            body = b""
            for chunk in answer.iter_bytes():
                body += chunk
                if len(body) > _DOCUMENT_BYTES:
                    raise ClientDocumentRefused("the document is larger than 64 KB")
            return body
    except httpx2.HTTPError as failed:
        raise ClientDocumentRefused(f"the document could not be fetched: {failed}") from failed


def client_from_document(client_id: str, body: bytes) -> OAuthClientInformationFull:
    """The client a metadata document describes, held to what this server accepts of one."""
    try:
        stated = json.loads(body)
    except ValueError as unreadable:
        raise ClientDocumentRefused("the document is not JSON") from unreadable
    if not isinstance(stated, dict) or stated.get("client_id") != client_id:
        raise ClientDocumentRefused("the document does not state the client_id it was fetched by")
    redirects = stated.get("redirect_uris")
    if not isinstance(redirects, list) or not redirects or not all(
        isinstance(uri, str) and acceptable_redirect(uri) for uri in redirects
    ):
        raise ClientDocumentRefused("redirect_uris must be https or loopback addresses")
    if not isinstance(stated.get("client_name"), str) or not stated["client_name"].strip():
        raise ClientDocumentRefused("the document names no client_name")
    return OAuthClientInformationFull(
        client_id=client_id, client_name=stated["client_name"].strip()[:200], redirect_uris=redirects,
        token_endpoint_auth_method="none", grant_types=["authorization_code", "refresh_token"],
        scope=" ".join(SCOPES),
    )


@dataclass(frozen=True, slots=True)
class PendingAuthorization:
    """A client's authorization request, waiting for the user's answer."""

    client_id: str
    client_name: str
    redirect_uri: str
    redirect_uri_provided_explicitly: bool
    state: str | None
    scopes: tuple[str, ...]
    code_challenge: str
    resource: str
    started: float

    @property
    def redirect_host(self) -> str:
        return urlsplit(self.redirect_uri).netloc

    @property
    def to_this_machine_only(self) -> bool:
        """The answer goes to whatever listens on the user's own machine — worth saying to the user."""
        return _is_loopback(urlsplit(self.redirect_uri).hostname)


class McpAuthorizationServer:
    """The provider behind the SDK's OAuth endpoints, for one deployment."""

    def __init__(
        self,
        identity: Identity,
        *,
        issuer: str,
        engagement: str | None,
        lifetimes: OAuthLifetimes = OAuthLifetimes(),
        fetch_document: Callable[[str], bytes] = fetch_client_document,
    ) -> None:
        self._identity = identity
        self.issuer = issuer.rstrip("/")
        self._engagement = engagement
        self._lifetimes = lifetimes
        self._fetch_document = fetch_document
        self._lock = threading.Lock()
        self._pending: dict[str, PendingAuthorization] = {}
        self._documents: dict[str, tuple[float, OAuthClientInformationFull]] = {}

    # -- resources ----------------------------------------------------------------------------------

    def mount_of(self, path: str) -> str | None:
        """The MCP mount a request path is under, by its path."""
        return next((mount for mount in MOUNT_SCOPES if path == mount or path.startswith(f"{mount}/")), None)

    def resource(self, mount: str, engagement: str | None = None) -> str:
        """The address a token is issued for: a mount, under an engagement where the address names one.

        A resource is an address of the deployment, and an engagement is part of its addresses
        (`/e/<engagement>/mcp/…`). So a token for one engagement's mount is not one for another's, by
        the same comparison that keeps a token for one mount from another mount.
        """
        return f"{self.issuer}{engagement_path(engagement)}{mount}"

    def metadata_url(self, mount: str, engagement: str | None = None) -> str:
        return f"{self.issuer}/.well-known/oauth-protected-resource{engagement_path(engagement)}{mount}"

    def is_a_resource(self, resource: str) -> bool:
        """Whether `resource` is a mount of this deployment, under an engagement or under none.

        Any name an engagement can be called is taken: whether one of that name is served is not said
        here, and a token for an address that serves nothing opens nothing.
        """
        stated = _RESOURCE.fullmatch(resource.removeprefix(self.issuer)) if resource.startswith(self.issuer) else None
        return stated is not None and stated["mount"] in MOUNT_SCOPES

    def access(self, token: str, mount: str, engagement: str | None = None) -> OAuthAccess | None:
        """Who a token acts for at `mount` of `engagement`; None unless it is a usable token issued for
        exactly that address. Under no engagement in the address, the one this deployment was started on."""
        found = grants.access_of(
            self._identity, token, engagement=engagement or self._engagement, now=epoch_seconds(),
        )
        return found if found is not None and found.resource == self.resource(mount, engagement) else None

    # -- clients ------------------------------------------------------------------------------------

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        parts = urlsplit(client_id)
        if parts.scheme == "https" and parts.path not in ("", "/"):
            return self._documented_client(client_id)
        with self._identity.store.reading() as view:
            document = view.oauth_client(client_id)
        return OAuthClientInformationFull.model_validate_json(document) if document else None

    def _documented_client(self, client_id: str) -> OAuthClientInformationFull | None:
        with self._lock:
            held = self._documents.get(client_id)
        if held is not None and time.monotonic() - held[0] < _DOCUMENT_SECONDS:
            return held[1]
        try:
            client = client_from_document(client_id, self._fetch_document(client_id))
        except ClientDocumentRefused:
            return None
        with self._lock:
            self._documents[client_id] = (time.monotonic(), client)
        return client

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        """Dynamic registration, the fallback for clients without a metadata document."""
        redirects = [str(uri) for uri in client_info.redirect_uris or []]
        if not redirects or not all(acceptable_redirect(uri) for uri in redirects):
            raise RegistrationError("invalid_redirect_uri", "redirect_uris must be https or loopback addresses")
        if client_info.client_id is None:
            raise RegistrationError("invalid_client_metadata", "no client_id was assigned")
        registered = client_info.model_copy(update={
            "scope": " ".join(SCOPES), "grant_types": ["authorization_code", "refresh_token"],
        })
        with self._identity.store.writing() as change:
            change.put_oauth_client(
                client_info.client_id, registered.model_dump_json(exclude_none=True), epoch_seconds(),
            )

    # -- the authorization request and the user's answer -------------------------------------------

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        """Keep the request and send the browser to the consent view of this application."""
        resource = (params.resource or "").rstrip("/")
        if not self.is_a_resource(resource):
            raise AuthorizeError("invalid_request", "resource must name one MCP address of this deployment")
        if client.client_id is None:
            raise AuthorizeError("unauthorized_client", "the client has no id")
        request_id = secrets.token_urlsafe(24)
        pending = PendingAuthorization(
            client_id=client.client_id, client_name=client.client_name or client.client_id,
            redirect_uri=str(params.redirect_uri),
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly, state=params.state,
            scopes=grants.granted_scopes(params.scopes), code_challenge=params.code_challenge, resource=resource,
            started=time.monotonic(),
        )
        with self._lock:
            self._drop_the_expired()
            while len(self._pending) >= _PENDING_LIMIT:
                self._pending.pop(next(iter(self._pending)))
            self._pending[request_id] = pending
        return f"{self.issuer}{CONSENT_PATH}?request={request_id}"

    def _drop_the_expired(self) -> None:
        oldest = time.monotonic() - PENDING_SECONDS
        for request_id in [held for held, pending in self._pending.items() if pending.started < oldest]:
            del self._pending[request_id]

    def pending(self, request_id: str) -> PendingAuthorization | None:
        with self._lock:
            self._drop_the_expired()
            return self._pending.get(request_id)

    def answer(self, request_id: str, principal_id: PrincipalId, *, approved: bool) -> str | None:
        """Where to send the browser once the user answered, or None for a request that is not waiting.

        A request is answered once. An approval carries a code; a refusal carries `access_denied`. Both
        carry `iss`."""
        with self._lock:
            self._drop_the_expired()
            pending = self._pending.pop(request_id, None)
        if pending is None:
            return None
        if not approved:
            return construct_redirect_uri(
                pending.redirect_uri, error="access_denied", state=pending.state, iss=self.issuer,
            )
        code = grants.issue_code(
            self._identity, client_id=pending.client_id, client_name=pending.client_name,
            principal_id=principal_id, scopes=pending.scopes, resource=pending.resource,
            code_challenge=pending.code_challenge, redirect_uri=pending.redirect_uri,
            redirect_uri_provided_explicitly=pending.redirect_uri_provided_explicitly, now=epoch_seconds(),
        )
        return construct_redirect_uri(pending.redirect_uri, code=code, state=pending.state, iss=self.issuer)

    # -- codes and tokens ---------------------------------------------------------------------------

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str,
    ) -> AuthorizationCode | None:
        client_id, now = client.client_id or "", epoch_seconds()
        grant = grants.code_grant(self._identity, authorization_code, client_id=client_id, now=now)
        if grant is None:
            # Unknown, expired, or presented again; a second presentation ends what the first issued.
            grants.end_what_a_spent_secret_issued(self._identity, authorization_code, client_id=client_id, now=now)
            return None
        return AuthorizationCode(
            code=authorization_code, scopes=list(grant.scopes), expires_at=float(grant.expires_at),
            client_id=grant.client_id, code_challenge=str(grant.detail["code_challenge"]),
            redirect_uri=str(grant.detail["redirect_uri"]),  # type: ignore[arg-type]
            redirect_uri_provided_explicitly=bool(grant.detail["redirect_uri_provided_explicitly"]),
            resource=grant.resource, subject=grant.principal_id,
        )

    def _token(self, issued: grants.IssuedTokens) -> OAuthToken:
        return OAuthToken(
            access_token=issued.access_token, token_type="Bearer", expires_in=issued.expires_in,
            scope=" ".join(issued.scopes), refresh_token=issued.refresh_token,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode,
    ) -> OAuthToken:
        try:
            return self._token(grants.redeem_code(
                self._identity, authorization_code.code, client_id=client.client_id or "",
                lifetimes=self._lifetimes, now=epoch_seconds(),
            ))
        except GrantRefused as refused:
            raise TokenError("invalid_grant", str(refused)) from refused

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        client_id, now = client.client_id or "", epoch_seconds()
        grant = grants.refresh_grant(self._identity, refresh_token, client_id=client_id, now=now)
        if grant is None or not grant.usable_at(now):
            grants.end_what_a_spent_secret_issued(self._identity, refresh_token, client_id=client_id, now=now)
            return None
        return RefreshToken(
            token=refresh_token, client_id=grant.client_id, scopes=list(grant.scopes), expires_at=grant.expires_at,
            resource=grant.resource, subject=grant.principal_id,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str],
    ) -> OAuthToken:
        try:
            return self._token(grants.rotate(
                self._identity, refresh_token.token, client_id=client.client_id or "",
                scopes=tuple(scopes) if scopes else None, lifetimes=self._lifetimes, now=epoch_seconds(),
            ))
        except GrantRefused as refused:
            raise TokenError("invalid_grant", str(refused)) from refused

    async def exchange_identity_assertion(
        self, client: OAuthClientInformationFull, params: IdentityAssertionParams,
    ) -> OAuthToken:
        """The enterprise-managed grant (an identity provider's assertion in place of the user's approval)
        is not offered: the routes are mounted without it, and this says so to anything that asks anyway."""
        raise TokenError("unsupported_grant_type", "this deployment issues tokens by authorization code only")

    async def load_access_token(self, token: str) -> AccessToken | None:
        found = grants.access_of(self._identity, token, engagement=self._engagement, now=epoch_seconds())
        if found is None:
            return None
        return AccessToken(
            token=token, client_id=found.client_id, scopes=list(found.scopes), resource=found.resource,
            subject=found.principal.id,
        )

    async def revoke_token(self, token: Any) -> None:
        grants.revoke(self._identity, token.token, client_id=token.client_id, now=epoch_seconds())
