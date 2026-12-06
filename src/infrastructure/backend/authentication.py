"""Who each request acts as, decided before anything handles it.

One layer for the REST API, the event stream, the documentation pages and the four MCP mounts, installed
directly inside the host guard. A single-user backend (`auth.mode: none`) admits every request as the local
owner and checks nothing else, so an existing installation behaves as it did.

A backend that serves accounts admits a request in this order:

1. **The client address** is observed (`ClientNetworks`). Where client ranges are configured, a request from
   outside them is refused, whatever it carries: at the MCP authorization server's addresses too, which
   need no principal.
2. **A bearer token** is the credential if one is presented, and it alone: a request carrying an unusable
   token is refused, never retried as a session. An `Mcp-Session-Id` is not looked at; it authenticates
   nothing.
3. **Otherwise the session cookie.** A session is ambient — the browser attaches it to any request it is
   asked to make — so a state-changing request that is not token-authenticated must also carry the request
   header a page of another origin cannot send, and name this deployment's exact origin in `Origin`.
4. **Otherwise nobody**, which only the operations the route policy declares public, the health check and
   the application's own files accept.

The principal is put on the request (`scope["state"]`) and bound as the acting principal for its duration,
and with it the scope its reads of repository content are made with and how far it reaches into the
assurance store.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from typing import Any

from src.application.access.acting import acting_as
from src.application.artifacts.visibility import reading_with, writing_with
from src.application.assurance.reader_reach import NO_REACH, reaching_with
from src.application.identity.oauth_grants import ACCESS_PREFIX as OAUTH_ACCESS_PREFIX
from src.application.identity.sessions import principal_of_session, still_admitted
from src.application.identity.tokens import principal_of_token
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import LOCAL_USER, Principal
from src.infrastructure.backend._access_startup import access_at
from src.infrastructure.backend.edge_refusals import CLIENT_ADDRESS_KEY, log_refusal
from src.infrastructure.backend.engagement_address import engagement_of
from src.infrastructure.backend.mcp_oauth_routes import is_an_oauth_address
from src.infrastructure.backend.session_cookie import session_id_in
from src.infrastructure.identity.mcp_oauth import MOUNT_SCOPES
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.error_responses import api_error_response
from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails
from src.infrastructure.rest.routers import _served

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

#: The header a browser page of this origin attaches to a state-changing request, and no other origin can
#: without a preflight this backend does not grant.
REQUEST_HEADER = "X-Arch-Request"
REQUEST_HEADER_VALUE = "1"

#: Where on the request the principal is kept; the observed client address is kept beside it
#: (`edge_refusals.CLIENT_ADDRESS_KEY`), where the log of refusals reads it too.
PRINCIPAL_KEY = "principal"

_STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_BEARER = re.compile(r"Bearer +(\S+)", re.IGNORECASE)

#: Everything under these needs a principal unless the route policy declares the operation public. What is
#: outside them is the application's own files, which carry no repository content.
PROTECTED_PREFIXES: tuple[str, ...] = (*_served.APPLICATION_ADDRESSES, "/docs", "/redoc", "/openapi.json")
HEALTH_PATH = "/health"


@dataclass(frozen=True, slots=True)
class _Refusal:
    status: int
    reason: str
    message: str

    #: The `WWW-Authenticate` value where the plain `Bearer` is not all there is to say: on an MCP mount of
    #: a deployment with an authorization server it tells an OAuth client where to get a token, or which
    #: scope the token it presented lacks.
    challenge: str | None = None

    def response(self) -> Any:
        if self.status == 401:
            headers = {"WWW-Authenticate": self.challenge or "Bearer"}
            error = ApiError(401, "unauthenticated", self.message, headers=headers)
        else:
            headers = {"WWW-Authenticate": self.challenge} if self.challenge else None
            error = ApiError(
                403, "forbidden", self.message, DenialDetails(reason_code=self.reason), headers=headers,
            )
        return api_error_response(error, request_id=uuid.uuid4().hex)


def _NOT_FOUND() -> Any:  # noqa: N802 - a constant answer, built per request for its request id
    """What an engagement that is not served and one the caller reads nothing of both answer."""
    return api_error_response(ApiError(404, "not_found", "Not found"), request_id=uuid.uuid4().hex)


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return str(value.decode("latin-1"))
    return None


def is_protected(path: str) -> bool:
    return path != HEALTH_PATH and any(
        path == prefix.rstrip("/") or path.startswith(prefix) for prefix in PROTECTED_PREFIXES
    )


class Authentication:
    """ASGI middleware resolving each request's principal, or refusing the request."""

    def __init__(self, app: ASGIApp, *, access: AccessRuntime, is_public: Callable[[str, str], bool]) -> None:
        self.app = app
        self._access = access
        self._is_public = is_public

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        admitted = self._admit(scope)
        if isinstance(admitted, _Refusal):
            log_refusal(scope, status=admitted.status, reason=admitted.reason)
            await admitted.response()(scope, receive, send)
            return
        scope.setdefault("state", {})[PRINCIPAL_KEY] = admitted
        if admitted is None:
            with reading_with(lambda: self._access.visibility_of(None)), reaching_with(lambda: NO_REACH):
                await self.app(scope, receive, send)
            return
        if is_protected(scope["path"]) and not self._is_there_for(admitted, engagement_of(scope)):
            await _NOT_FOUND()(scope, receive, send)
            return
        # The engagement the address named was bound outside this layer; the scopes are worked out for it.
        here = access_at(self._access)
        with (
            acting_as(admitted), reading_with(lambda: here.visibility_of(admitted)),
            writing_with(lambda: here.writable_of(admitted)), reaching_with(lambda: here.assurance_reach_of(admitted)),
        ):
            await self.app(scope, receive, self._ending_with_the_credential(admitted, send))

    def _is_there_for(self, principal: Principal, engagement: str | None) -> bool:
        """Whether the engagement an address named exists as far as `principal` can tell: it is served,
        and they read something of it. An address that names none is not judged here."""
        if engagement is None:
            return True
        if _served.find(engagement) is None:
            return False
        return access_at(self._access).reads_something_here(principal)

    def _ending_with_the_credential(self, principal: Principal, send: Send) -> Send:
        """`send`, for a response that may outlive its admission: an event stream ends when the credential does.

        A request is admitted once, and an event stream or an MCP response stream is one request that stays
        open. Before each further part of such a stream, the credential is asked for again; once it would
        no longer admit the principal, the stream is closed and nothing more is delivered on it.
        """
        identity = self._access.identity
        if identity is None:
            return send
        streaming = ended = False

        async def guarded(message: Message) -> None:
            nonlocal streaming, ended
            if ended:
                raise OSError("The stream was closed: its credential no longer admits the principal.")
            if message["type"] == "http.response.start":
                streaming = any(
                    name == b"content-type" and value.startswith(b"text/event-stream")
                    for name, value in message.get("headers", [])
                )
            elif streaming and message["type"] == "http.response.body" and message.get("more_body"):
                if not still_admitted(identity, principal, now=epoch_seconds()):
                    ended = True
                    await send({"type": "http.response.body", "body": b"", "more_body": False})
                    raise OSError("The stream was closed: its credential no longer admits the principal.")
            await send(message)

        return guarded

    def _admit(self, scope: Scope) -> Principal | None | _Refusal:
        """The principal, None for a request that needs none, or why the request is refused."""
        access = self._access
        if access.identity is None:
            return LOCAL_USER
        method, path = scope["method"], scope["path"]
        peer = scope.get("client")
        client = access.networks.client_address(
            peer[0] if peer else None, _header(scope, access.settings.client_address_header.lower().encode()),
        )
        scope.setdefault("state", {})[CLIENT_ADDRESS_KEY] = client
        # The authorization server's addresses need no principal and are the deployment's all the same: a
        # deployment that names its networks is not signed in to, by a browser or by a client, from outside.
        if not is_protected(path) and not (access.oauth is not None and is_an_oauth_address(path)):
            return None
        if not access.networks.admits(client):
            return _Refusal(403, "client_network", "This deployment is not reachable from your network address.")
        if not is_protected(path):
            return None
        now = epoch_seconds()
        mount = access.oauth.mount_of(path) if access.oauth is not None else None
        engagement = engagement_of(scope)
        challenge = self._challenge(mount, engagement)
        if bearer := _BEARER.fullmatch(_header(scope, b"authorization") or ""):
            if bearer.group(1).startswith(OAUTH_ACCESS_PREFIX):
                return self._admit_an_oauth_client(bearer.group(1), mount, engagement)
            principal = principal_of_token(access.identity, bearer.group(1), source=client, now=now)
            return principal or _Refusal(401, "token", "The access token is not valid.", challenge)
        session_id = session_id_in(_header(scope, b"cookie"), access.settings.transport)
        principal = principal_of_session(access.identity, session_id, now=now) if session_id else None
        if principal is None and not self._is_public(method, path):
            return _Refusal(401, "session", "Log in to use this deployment.", challenge)
        # Reached by a session, or by nobody on a public operation: either way a browser may have been made
        # to send it, and a login made that way would put the victim into the attacker's account.
        if method in _STATE_CHANGING and (refusal := self._cross_site(scope)):
            return refusal
        return principal

    def _challenge(
        self, mount: str | None, engagement: str | None = None, *, lacking: bool = False,
    ) -> str | None:
        """What an OAuth client is told at an MCP mount: where the resource's metadata is and which scopes
        the mount needs; with `lacking`, that the token it presented does not carry them."""
        oauth = self._access.oauth
        if oauth is None or mount is None:
            return None
        where = oauth.metadata_url(mount, engagement)
        told = f'resource_metadata="{where}", scope="{" ".join(MOUNT_SCOPES[mount])}"'
        return f'Bearer error="insufficient_scope", {told}' if lacking else f"Bearer {told}"

    def _admit_an_oauth_client(
        self, token: str, mount: str | None, engagement: str | None,
    ) -> Principal | _Refusal:
        """An OAuth access token is for one MCP mount of one engagement and nothing else: not for another
        mount, not for the same mount of another engagement, and not for the REST surface. At its mount it
        must carry every scope the mount needs."""
        oauth = self._access.oauth
        found = oauth.access(token, mount, engagement) if oauth is not None and mount is not None else None
        if found is None:
            challenge = self._challenge(mount, engagement)
            return _Refusal(401, "token", "The access token is not valid here.", challenge)
        if mount is not None and not set(MOUNT_SCOPES[mount]) <= set(found.scopes):
            return _Refusal(
                403, "insufficient_scope", "The access token does not carry the scope this address needs.",
                self._challenge(mount, engagement, lacking=True),
            )
        return found.principal

    def _cross_site(self, scope: Scope) -> _Refusal | None:
        """Why a state-changing request without a token is not this deployment's own page asking."""
        if _header(scope, REQUEST_HEADER.lower().encode()) != REQUEST_HEADER_VALUE:
            return _Refusal(403, "request_header_required", f"A changing request carries `{REQUEST_HEADER}: 1`.")
        if (_header(scope, b"origin") or "").lower() != self._access.settings.public_origin:
            return _Refusal(403, "origin_mismatch", "The request does not come from this deployment's own address.")
        return None


def is_public_operation(method: str, path: str) -> bool:
    """Whether the request addresses an operation the route policy declares reachable without a principal."""
    from src.infrastructure.rest.route_policy import row_for_request  # noqa: PLC0415

    row = row_for_request(method, path)
    return row is not None and row.gate == "public"
