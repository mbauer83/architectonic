"""A principal: who a request, a queued job or a commit acts as, and which credential carried it.

The identity is opaque. A principal holds no name and no e-mail address: those are read from the identity
store where a page or a commit needs them, so they can be removed in one place while every record that
names the principal — a journal entry, a decision, a job — keeps meaning the same account.

The credential is part of the principal because it bounds what the principal may do. A browser session
can administer; a personal access token never can, and reaches only what its scope names.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import NewType

from src.domain.identity.token_scope import TokenScope

PrincipalId = NewType("PrincipalId", str)

_ACCOUNT_PREFIX = "usr_"


def new_principal_id() -> PrincipalId:
    """A fresh account identity: 128 random bits, so one is never issued twice."""
    return PrincipalId(f"{_ACCOUNT_PREFIX}{secrets.token_hex(16)}")


@dataclass(frozen=True, slots=True)
class SessionCredential:
    """A browser session; `session_ref` names the server-side row, never the cookie's value."""

    session_ref: str
    #: The account's password was chosen by somebody else and its holder has not replaced it yet. Such a
    #: session may replace the password and log out, and nothing else.
    password_change_due: bool = False


@dataclass(frozen=True, slots=True)
class TokenCredential:
    """A personal access token, with the name its owner gave it and the scope it was minted with."""

    token_id: str
    name: str
    scope: TokenScope


@dataclass(frozen=True, slots=True)
class ImplicitCredential:
    """No credential was presented: the single local user, or work the server does for itself."""


Credential = SessionCredential | TokenCredential | ImplicitCredential


@dataclass(frozen=True, slots=True)
class Principal:
    id: PrincipalId
    credential: Credential

    @property
    def token(self) -> TokenCredential | None:
        return self.credential if isinstance(self.credential, TokenCredential) else None

    @property
    def in_session(self) -> bool:
        return isinstance(self.credential, SessionCredential)


#: Every request of a backend that runs without accounts (`auth.mode: none`): the one person at this machine.
LOCAL_USER = Principal(PrincipalId("local-user"), ImplicitCredential())

#: Work the server starts itself: background sync, scheduled verification, maintenance.
SYSTEM = Principal(PrincipalId("system"), ImplicitCredential())
