"""Response contracts for the access surface: who the caller is, and how the deployment is reached."""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.wire_shape import Closed


class AccessPrincipalResponse(Closed):
    """The caller. `login` and `display_name` are null for the single local owner, who has no account."""

    id: str
    login: str | None
    display_name: str | None
    #: Whether the caller administers the deployment.
    system_owner: bool
    #: What carried the caller: a browser session, a personal access token, or nothing (single-user mode).
    credential: Literal["session", "token", "implicit"]


class AccessNoticeResponse(Closed):
    """Something every system owner is told at their next login, such as a local recovery of an owner."""

    at: int
    kind: str
    detail: str


class AccessStateResponse(Closed):
    """How this deployment is reached and who the caller is.

    Readable without logging in, because the login page needs `mode` and `transport` before anyone has:
    under `http` it says that the connection is not encrypted.
    """

    mode: Literal["none", "required"]
    transport: Literal["http", "https"]
    authenticated: bool
    principal: AccessPrincipalResponse | None
    #: The address the server observes this request to come from; what a client-network rule is checked on.
    client_address: str | None
    notices: list[AccessNoticeResponse]
