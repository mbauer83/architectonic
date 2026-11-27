"""Canonical route policy for the access surface: the session, one's own state, one's own tokens.

Logging in and reading the access state are `public`: they are how a request without a principal gets one,
and what the login page reads to say how the deployment is reached. Everything here is `no-store` — the
default — because every answer is about the caller.
"""

from __future__ import annotations

from src.infrastructure.rest.route_policy._types import BODYLESS, TYPED, RouteRow

#: A login carries a name and a password and nothing else.
_LOGIN_BODY_BYTES = 8 * 1024

ACCESS_ROWS: tuple[RouteRow, ...] = (
    RouteRow("GET", "/api/access/me", "singleton", "access_read_state", TYPED, gate="public"),
    RouteRow(
        "POST", "/api/access/session", "singleton", "access_open_session", TYPED,
        mutation_domain="identity", gate="public", max_body_bytes=_LOGIN_BODY_BYTES,
    ),
    RouteRow(
        "DELETE", "/api/access/session", "singleton", "access_close_session", BODYLESS, mutation_domain="identity",
    ),
)
