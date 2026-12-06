"""One line in the log for each request refused before the application sees it.

The request log is inside authentication and the server's access log is off, so whatever the layers in front
refuse — a name this backend does not serve, an address outside the client networks, a missing or unusable
credential, a body larger than the operation reads, a request over a limit before sign-in — is told here, once,
with the status, the reason and the client address. A deployment reachable from outside needs that to see
guessing and scanning; the proxy's access log says the rest.

The path is written as a quoted literal, so nothing a client puts in it starts a line of its own.
"""

from __future__ import annotations

import logging
from collections.abc import MutableMapping
from typing import Any

logger = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]

#: Where authentication keeps the client address it observed on the request.
CLIENT_ADDRESS_KEY = "client_address"


def client_of(scope: Scope) -> str | None:
    """The client address as observed — through a declared proxy where there is one — or else the peer's."""
    observed = scope.get("state", {}).get(CLIENT_ADDRESS_KEY)
    peer = scope.get("client")
    return str(observed) if observed else (str(peer[0]) if peer else None)


def log_refusal(scope: Scope, *, status: int, reason: str) -> None:
    logger.warning(
        "Refused: status=%d reason=%s method=%s path=%r client=%s",
        status, reason, scope.get("method", ""), scope.get("path", ""), client_of(scope),
    )
