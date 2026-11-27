"""The session cookie: its name and attributes per transport, written and read in this one place.

Over HTTPS the cookie carries the `__Host-` prefix, which a browser accepts only with `Secure`, `Path=/`
and no `Domain`: it cannot be set by a sibling host or over plain HTTP. An intranet deployment without TLS
cannot use the prefix or `Secure`; it gets a host-only cookie under another name. Both are `HttpOnly`, so
no script reads them, and `SameSite=Strict`, so no other site's request carries them.

The transport comes from the settings, never from the request.
"""

from __future__ import annotations

from http.cookies import CookieError, SimpleCookie

from src.config.auth_settings import Transport

_NAMES: dict[Transport, str] = {"https": "__Host-arch_session", "http": "arch_session"}


def cookie_name(transport: Transport) -> str:
    return _NAMES[transport]


def _attributes(transport: Transport) -> str:
    return "Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if transport == "https" else "")


def set_session_cookie(transport: Transport, session_id: str, *, max_age_seconds: int) -> str:
    """The `Set-Cookie` value that gives the browser `session_id`."""
    return f"{cookie_name(transport)}={session_id}; Max-Age={max_age_seconds}; {_attributes(transport)}"


def clear_session_cookie(transport: Transport) -> str:
    """The `Set-Cookie` value that makes the browser forget its session id."""
    return f"{cookie_name(transport)}=; Max-Age=0; {_attributes(transport)}"


def session_id_in(cookie_header: str | None, transport: Transport) -> str | None:
    """The session id a request's `Cookie` header carries for this transport, or None."""
    if not cookie_header:
        return None
    try:
        morsel = SimpleCookie(cookie_header).get(cookie_name(transport))
    except CookieError:
        return None
    return morsel.value or None if morsel is not None else None
