"""How often anybody may ask what answers before sign-in, per client address and over all of them.

The request limits of `rest.rate_limits` count against a principal; a request that has none — a login, a
password reset, a link redeemed, a single sign-on started or completed, a client registered, an authorization
asked for, a token exchanged — had nothing to count against. Each of them costs this deployment something:
a password checked, a mail sent, an authorization or a sign-on attempt held for ten minutes, a client kept.
So they are counted here, per client address (`limits.address_sign_ins_per_minute`) and over every address
together (`limits.sign_ins_per_minute`), and a request over either is refused with `429 rate_limited`.

The overall limit is what keeps a flood from many addresses from displacing the authorizations and sign-on
attempts in flight: each is held for ten minutes, among at most 2000, so the default lets fewer than 2000
arrive in that time.

What answers before sign-in is the route policy's public operations and the authorization server's
endpoints, which are no operations of the manifest and so pass no dependency of the application: the count
is taken here, inside authentication, where the request's principal and client address are known.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from src.infrastructure.backend.authentication import PRINCIPAL_KEY, is_public_operation
from src.infrastructure.backend.edge_refusals import CLIENT_ADDRESS_KEY, log_refusal
from src.infrastructure.backend.mcp_oauth_routes import OAUTH_ENDPOINTS
from src.infrastructure.rest.contracts.error_responses import api_error_response
from src.infrastructure.rest.rate_limits import RateLimited, rate_limits_of

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def is_before_sign_in(scope: Scope) -> bool:
    """Whether a request is made by nobody, to an address that answers nobody."""
    state = scope.get("state", {})
    return state.get(PRINCIPAL_KEY) is None and (
        scope["path"] in OAUTH_ENDPOINTS or is_public_operation(scope["method"], scope["path"])
    )


class LimitsBeforeSignIn:
    """ASGI middleware counting what is asked before sign-in, and refusing what is over a limit."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Read per request, from the application: a backend that serves no accounts holds none.
        limits = rate_limits_of(scope["app"]) if scope["type"] == "http" else None
        if limits is not None and is_before_sign_in(scope):
            admitted = limits.admit_before_sign_in(scope["state"].get(CLIENT_ADDRESS_KEY))
            if isinstance(admitted, RateLimited):
                log_refusal(scope, status=429, reason=admitted.limit)
                await api_error_response(admitted.api_error(), request_id=uuid.uuid4().hex)(scope, receive, send)
                return
        await self.app(scope, receive, send)
