"""What every identity use case is handed: the store, the journal, the hasher, the key and the periods.

Composed once, at a composition root. The key is the deployment's pepper, read from a secret file kept
outside the identity store's volume: a copy of the store alone yields no usable session id or token.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Literal

from src.application.identity.ports import BreachedPasswords, IdentityStore, PasswordHasher, RevocationJournal

RefusalCode = Literal[
    "login_taken",
    "email_taken",
    "password_unacceptable",
    "password_common",
    "password_breached",
    "password_contains_context_word",
    "reset_link_validity",
    "invitation_link_validity",
    "assurance_transport_level",
    "deployment_only_role",
    "unknown_account",
    "unknown_group",
    "unknown_token",
    "unknown_grant",
    "last_system_administrator",
    "token_lifetime",
    "token_name",
    "not_the_owner_of_the_token",
    "unknown_role",
    "group_scope",
    "group_authority",
    "group_name",
    "group_mapped",
    "group_holds_roles",
    "space_name",
    "space_member",
    "space_member_placed",
    "space_exists",
    "space_in_use",
    "unknown_space",
    "link_unusable",
    "provider_account",
    "display_name_unacceptable",
    "email_unacceptable",
    "password_links_off",
]


class IdentityRefused(Exception):
    """An identity change that is not made, with the code a client branches on."""

    def __init__(self, code: RefusalCode, message: str) -> None:
        self.code: RefusalCode = code
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class HeldElsewhere:
    """A content group a space was to hold, and the space that holds it already."""

    engagement: str
    kind: str
    group: str
    space: str


class SpaceMemberPlaced(IdentityRefused):
    """A space was to hold content groups another space holds already: which, and where."""

    def __init__(self, held: tuple[HeldElsewhere, ...]) -> None:
        self.held = held
        named = ", ".join(f"{one.engagement}: {one.kind} group {one.group} (in {one.space})" for one in held)
        super().__init__("space_member_placed", f"Already in another space: {named}.")


@dataclass(frozen=True, slots=True)
class IdentityPeriods:
    session_idle_seconds: int = 30 * 60
    session_absolute_seconds: int = 12 * 3600
    login_failure_limit: int = 10
    login_lock_seconds: int = 15 * 60
    token_default_days: int = 30
    token_max_days: int = 90
    deactivated_retention_days: int = 90
    #: How long an invitation to set a first password stays usable, and a reset of an existing one.
    invite_seconds: int = 72 * 3600
    reset_seconds: int = 3600
    #: The least time between two resets sent to one account because somebody typed its login name.
    reset_request_spacing_seconds: int = 300


@dataclass(frozen=True, slots=True)
class Identity:
    store: IdentityStore
    journal: RevocationJournal
    hasher: PasswordHasher
    pepper: bytes
    periods: IdentityPeriods = IdentityPeriods()
    #: The login names that may log in with a password; None admits every account. Set where a deployment
    #: keeps passwords for its break-glass administrators only and sends everyone else through its identity provider.
    password_logins: frozenset[str] | None = None
    #: The host name the deployment is reached by: a word no password here may contain. None where the
    #: deployment states no public origin.
    host_name: str | None = None
    #: Passwords exposed in breaches, none of which is accepted; None where the deployment provides no list.
    breached_passwords: BreachedPasswords | None = None

    def admits_a_password_for(self, login: str) -> bool:
        return self.password_logins is None or login.strip().casefold() in self.password_logins

    def keyed_digest(self, epoch: str, secret: str) -> str:
        """The stored form of a session id or a token: HMAC-SHA-256 under a key of the pepper and the epoch.

        The epoch is part of the key so that a restored store, which starts a new epoch, accepts no
        credential issued before the restore — without the secret file having to change.
        """
        key = hmac.new(self.pepper, epoch.encode("ascii"), hashlib.sha256).digest()
        return hmac.new(key, secret.encode("utf-8"), hashlib.sha256).hexdigest()
