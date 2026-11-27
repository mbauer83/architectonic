"""Whether this backend may listen on an address other hosts can reach.

Without `auth.mode: required` the backend has no authentication of its own: whoever reaches its port
can read and write the repositories it serves. On the loopback interface only this machine can reach
it. Anywhere else, either the backend authenticates every request (`auth.mode: required`), or the
deployment supplies the access boundary itself — a VPN, a firewall, an authenticating reverse proxy —
and says so by opting in, by the flag or by the setting. The refusal names all of them.

A container is the ordinary case for opting in: it must listen on all of its own interfaces for a
published port to reach it, and what is exposed is then decided by where the port is published.
"""

from __future__ import annotations

import ipaddress

#: The command-line opt-in.
REMOTE_OPT_IN_FLAG = "--allow-remote-without-auth"
#: The same opt-in in `config/settings.yaml`.
REMOTE_OPT_IN_SETTING = "backend.allow_remote_without_auth"
#: The setting under which a remote bind needs no opt-in, because every request is authenticated.
AUTH_REQUIRED_SETTING = "auth.mode: required"

_LOOPBACK_NAMES = frozenset({"localhost"})


def is_loopback(host: str) -> bool:
    """True when `host` names only this machine: `localhost`, or a loopback address in either family."""
    candidate = host.strip().lower()
    if candidate in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(candidate.strip("[]")).is_loopback
    except ValueError:
        return False


def bind_refusal(host: str, *, opted_in: bool, authenticated: bool = False) -> str | None:
    """Why the backend must not listen on `host`, or None when it may."""
    if authenticated or opted_in or is_loopback(host):
        return None
    return (
        f"refusing to listen on {host!r}: the backend runs without authentication, so any host that "
        "reaches this address could read and change the repositories it serves. Listen on 127.0.0.1, "
        f"set `{AUTH_REQUIRED_SETTING}` in config/settings.yaml, or put an access boundary in front of it "
        f"(VPN, firewall, authenticating proxy) and opt in with {REMOTE_OPT_IN_FLAG} or "
        f"`{REMOTE_OPT_IN_SETTING}: true`."
    )
