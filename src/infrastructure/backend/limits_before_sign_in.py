"""How often anybody may sign in, per client address and over all of them.

The request limits of `rest.rate_limits` count against a principal; a step of signing in asked by nobody — a
login, a password reset asked for or a link redeemed, a single sign-on started or completed, a client
registered, an authorization asked for, a token exchanged — had nothing to count against. Each of them costs
this deployment something: a password checked, a mail sent, an authorization or a sign-on attempt held for ten
minutes, a client kept. So they are counted here, per client address (`limits.address_sign_ins_per_minute`)
and over every address together (`limits.sign_ins_per_minute`), and a request over either is refused with
`429 rate_limited`.

The overall limit is what keeps a flood from many addresses from displacing the authorizations and sign-on
attempts in flight: each is held for ten minutes, among at most 2000, so the default lets fewer than 2000
arrive in that time.

What is counted is named where it is declared: the operations whose route-policy row is `sign_in`, and the
authorization server's `OAUTH_SIGN_IN_ENDPOINTS`, which are no operations of the manifest and so pass no
dependency of the application. Every other request made before sign-in — the access state the login page
reads on every load, the authorization server's metadata — costs nothing and is not counted. The count is
taken here, inside authentication, where the request's principal and client address are known.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.backend.edge_refusals import CLIENT_ADDRESS_KEY, log_refusal
from src.infrastructure.backend.mcp_oauth_routes import OAUTH_SIGN_IN_ENDPOINTS
from src.infrastructure.rest.contracts.error_responses import api_error_response
from src.infrastructure.rest.rate_limits import RateLimited, rate_limits_of
from src.infrastructure.rest.route_policy import row_for_request

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def is_sign_in_by_nobody(scope: Scope) -> bool:
    """Whether a request is a step of signing in, made by nobody."""
    if scope.get("state", {}).get(PRINCIPAL_KEY) is not None:
        return False
    if scope["path"] in OAUTH_SIGN_IN_ENDPOINTS:
        return True
    row = row_for_request(scope["method"], scope["path"])
    return row is not None and row.sign_in


class LimitsBeforeSignIn:
    """ASGI middleware counting the steps of signing in asked by nobody, and refusing what is over a limit."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Read per request, from the application: a backend that serves no accounts holds none.
        limits = rate_limits_of(scope["app"]) if scope["type"] == "http" else None
        if limits is not None and is_sign_in_by_nobody(scope):
            admitted = limits.admit_before_sign_in(scope["state"].get(CLIENT_ADDRESS_KEY))
            if isinstance(admitted, RateLimited):
                log_refusal(scope, status=429, reason=admitted.limit)
                await api_error_response(admitted.api_error(), request_id=uuid.uuid4().hex)(scope, receive, send)
                return
        await self.app(scope, receive, send)
