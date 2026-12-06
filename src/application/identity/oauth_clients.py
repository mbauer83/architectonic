"""The clients registered with the MCP authorization server, and how many of them it keeps.

Dynamic registration answers anybody who reaches the authorization server, before anyone has signed in, so
what it writes is bounded. A client is registered to ask for an approval, and an approval asked for is
answered within minutes; a client that has obtained no grant an hour after registering never will, and is
removed. Beyond `REGISTERED_CLIENT_LIMIT` clients, registration is refused until some are removed.

A client that has obtained a grant is kept: its tokens name it, and they are refreshed under its id.
"""

from __future__ import annotations

from src.application.identity.context import Identity

#: The registered clients kept at most.
REGISTERED_CLIENT_LIMIT = 1000
#: How long a registered client may go without obtaining a grant before it is removed.
UNGRANTED_CLIENT_SECONDS = 3600


class RegistrationsFull(Exception):
    """As many clients are registered as this deployment keeps."""


def register_client(identity: Identity, client_id: str, document: str, *, now: int) -> None:
    """Keep `client_id` and its document, after removing the clients that never obtained a grant."""
    with identity.store.writing() as change:
        change.drop_ungranted_oauth_clients(registered_before=now - UNGRANTED_CLIENT_SECONDS)
        if change.oauth_client(client_id) is None and change.oauth_client_count() >= REGISTERED_CLIENT_LIMIT:
            raise RegistrationsFull(f"this deployment keeps at most {REGISTERED_CLIENT_LIMIT} registered clients")
        change.put_oauth_client(client_id, document, now)
