"""The `auth:` section of the settings document: who may reach this backend, and how a browser holds a session.

Two modes. `none` is the single-user mode a local installation runs in: no accounts, every request is
the one local owner, and the backend listens on the loopback only. `required` means accounts, sessions
and personal access tokens.

The transport is stated, never guessed from a request: `https` gives the browser a `__Host-` prefixed
`Secure` cookie, `http` (an intranet without TLS) a host-only cookie without the prefix. A deployment
that moves to HTTPS changes this one value and its public origin.

A value this module cannot read is refused (`AuthSettingsInvalid`) rather than replaced by a default: a
misspelt `mode: requierd` must not start a backend without authentication.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, cast
from urllib.parse import urlsplit

from src.config import settings

AuthMode = Literal["none", "required"]
Transport = Literal["http", "https"]

#: The most consecutive failed logins an account may be given, whatever the setting says.
LOGIN_FAILURE_CEILING = 100
#: The longest a personal access token may live, in days, whatever the setting says.
TOKEN_LIFETIME_CEILING_DAYS = 90

_DEFAULTS: dict[str, object] = {
    "mode": "none",
    "transport": "https",
    "public_origin": None,
    "session_idle_minutes": 30,
    "session_absolute_hours": 12,
    "login_failure_limit": 10,
    "login_lock_minutes": 15,
    "client_networks": [],
    "trusted_proxies": [],
    "client_address_header": "X-Forwarded-For",
    "identity_store": None,
    "revocation_journal": None,
    "token_default_days": 30,
    "token_max_days": TOKEN_LIFETIME_CEILING_DAYS,
    "deactivated_retention_days": 90,
    "decision_log_retention_days": 180,
    "revocation_journal_retention_days": None,
    "declared_backup_retention_days": None,
}


class AuthSettingsInvalid(ValueError):
    """The `auth:` section states something this backend cannot act on."""


@dataclass(frozen=True, slots=True)
class AuthSettings:
    mode: AuthMode
    transport: Transport
    #: `scheme://host[:port]` the browser addresses this deployment by; state-changing session requests
    #: must name exactly this in `Origin`.
    public_origin: str | None
    session_idle_seconds: int
    session_absolute_seconds: int
    login_failure_limit: int
    login_lock_seconds: int
    #: CIDR ranges logins and tokens are accepted from; empty accepts any address.
    client_networks: tuple[str, ...]
    #: Peers whose `client_address_header` is believed; any other peer is its own client address.
    trusted_proxies: tuple[str, ...]
    client_address_header: str
    identity_store: str | None
    revocation_journal: str | None
    token_default_days: int
    token_max_days: int
    deactivated_retention_days: int
    #: How long the decision log keeps a decision and a day's read counts.
    decision_log_retention_days: int
    #: [Q-B] Per deployment. None means "as long as the declared backup retention".
    revocation_journal_retention_days: int | None
    declared_backup_retention_days: int | None

    @property
    def required(self) -> bool:
        return self.mode == "required"

    @property
    def journal_retention_days(self) -> int | None:
        """How long journal entries are kept: the setting, else the declared backup retention, else for ever."""
        return self.revocation_journal_retention_days or self.declared_backup_retention_days

    @property
    def journal_retention_is_shorter_than_backups(self) -> bool:
        kept, backups = self.revocation_journal_retention_days, self.declared_backup_retention_days
        return kept is not None and backups is not None and kept < backups



def _choice(section: dict[str, object], key: str, allowed: tuple[str, ...]) -> str:
    value = section[key]
    if value not in allowed:
        raise AuthSettingsInvalid(f"auth.{key} must be one of {', '.join(allowed)}; it is {value!r}.")
    return cast(str, value)


def _positive(section: dict[str, object], key: str, *, ceiling: int | None = None) -> int:
    value = section[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise AuthSettingsInvalid(f"auth.{key} must be a whole number of at least 1; it is {value!r}.")
    return value if ceiling is None else min(value, ceiling)


def _optional_positive(section: dict[str, object], key: str) -> int | None:
    return None if section[key] is None else _positive(section, key)


def _texts(section: dict[str, object], key: str) -> tuple[str, ...]:
    value = section[key]
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise AuthSettingsInvalid(f"auth.{key} must be a list of texts; it is {value!r}.")
    return tuple(item.strip() for item in value)


def _optional_text(section: dict[str, object], key: str) -> str | None:
    value = section[key]
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AuthSettingsInvalid(f"auth.{key} must be a text; it is {value!r}.")
    return value.strip()


def _origin(section: dict[str, object], transport: Transport, *, needed: bool) -> str | None:
    """The public origin, normalised to `scheme://host[:port]`, and held to the stated transport."""
    stated = _optional_text(section, "public_origin")
    if stated is None:
        if needed:
            raise AuthSettingsInvalid(
                "auth.public_origin is required with auth.mode: required — the address browsers reach this "
                "deployment by, as scheme://host[:port]."
            )
        return None
    parts = urlsplit(stated)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.path.strip("/") or parts.query:
        raise AuthSettingsInvalid(f"auth.public_origin must be scheme://host[:port]; it is {stated!r}.")
    if parts.scheme != transport:
        raise AuthSettingsInvalid(
            f"auth.public_origin is {parts.scheme} while auth.transport is {transport}; state the same one in both."
        )
    return f"{parts.scheme}://{parts.netloc.lower()}"


def auth_settings() -> AuthSettings:
    """The `auth:` section as configured now. Raises `AuthSettingsInvalid` on a value it cannot act on."""
    # Through the module, so a test that replaces `settings.load_settings` is read here too.
    raw = settings.load_settings().get("auth")
    return auth_settings_from(raw if isinstance(raw, dict) else {})


def auth_settings_from(stated: Mapping[str, object]) -> AuthSettings:
    """The settings a section stating `stated` gives; an empty one is a single-user installation."""
    section = {**_DEFAULTS, **stated}
    mode = cast(AuthMode, _choice(section, "mode", ("none", "required")))
    transport = cast(Transport, _choice(section, "transport", ("http", "https")))
    token_max_days = _positive(section, "token_max_days", ceiling=TOKEN_LIFETIME_CEILING_DAYS)
    return AuthSettings(
        mode=mode,
        transport=transport,
        public_origin=_origin(section, transport, needed=mode == "required"),
        session_idle_seconds=_positive(section, "session_idle_minutes") * 60,
        session_absolute_seconds=_positive(section, "session_absolute_hours") * 3600,
        login_failure_limit=_positive(section, "login_failure_limit", ceiling=LOGIN_FAILURE_CEILING),
        login_lock_seconds=_positive(section, "login_lock_minutes") * 60,
        client_networks=_texts(section, "client_networks"),
        trusted_proxies=_texts(section, "trusted_proxies"),
        client_address_header=_optional_text(section, "client_address_header") or "X-Forwarded-For",
        identity_store=_optional_text(section, "identity_store"),
        revocation_journal=_optional_text(section, "revocation_journal"),
        token_default_days=min(_positive(section, "token_default_days"), token_max_days),
        token_max_days=token_max_days,
        deactivated_retention_days=_positive(section, "deactivated_retention_days"),
        decision_log_retention_days=_positive(section, "decision_log_retention_days"),
        revocation_journal_retention_days=_optional_positive(section, "revocation_journal_retention_days"),
        declared_backup_retention_days=_optional_positive(section, "declared_backup_retention_days"),
    )
