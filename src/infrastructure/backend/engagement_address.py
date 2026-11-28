"""The engagement a request is about is in its address: `/e/<engagement>/…`.

This layer reads it, once, for REST, the application's pages and the MCP mounts alike. It removes the
prefix, so everything inside sees the address it has always seen, and binds the name for the duration of
the request, so that "the repository" means that engagement's wherever it is asked for
(`rest.routers._served`).

It decides nothing about whether the caller may be there. That needs the principal, which the
authentication layer resolves inside this one: an engagement that is not served, or that the principal
reads nothing of, is answered there as not found — the same answer, so an address does not tell a caller
which engagements exist.

An address without the prefix binds nothing. With one engagement served it means that one; with several,
anything that needs a repository finds none.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from src.infrastructure.rest.routers import _served

Scope = MutableMapping[str, Any]
ASGIApp = Callable[[Scope, Any, Any], Awaitable[None]]

#: Where on the request the addressed engagement's name is kept; absent where the address names none.
ENGAGEMENT_KEY = "engagement"

#: A name is what a directory under `engagements/` may be called. Anything else is not an engagement
#: address, and is left for the application to not find.
_ADDRESS = re.compile(r"/e/(?P<name>[A-Za-z0-9][A-Za-z0-9._-]{0,63})(?P<rest>/.*)?")


def engagement_of(scope: Scope) -> str | None:
    """The engagement the request's address named."""
    name: str | None = scope.get("state", {}).get(ENGAGEMENT_KEY)
    return name


class EngagementAddress:
    """ASGI middleware taking the engagement out of the address and binding it for the request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        addressed = _ADDRESS.fullmatch(scope["path"]) if scope["type"] == "http" else None
        if addressed is None:
            await self.app(scope, receive, send)
            return
        name, rest = addressed["name"], addressed["rest"] or "/"
        inner = dict(scope)
        inner["path"] = rest
        inner["raw_path"] = rest.encode("utf-8")
        inner["state"] = {**scope.get("state", {}), ENGAGEMENT_KEY: name}
        with _served.serving(name):
            await self.app(inner, receive, send)
