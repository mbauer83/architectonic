"""The `auth:` section of the settings document: who may reach this backend, and how a browser holds a session.

Two modes. `none` is the single-user mode a local installation runs in: no accounts, every request is
the one local user, and the backend listens on the loopback only. `required` means accounts, sessions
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
from src.config.unknown_settings import refusal_of_unknown
from src.domain.identity.link_validity import INVITATION_LINK, RESET_LINK, ValidityRange

AuthMode = Literal["none", "required"]
PasswordLogin = Literal["everyone", "break_glass"]
Transport = Literal["http", "https"]

#: The most consecutive failed logins an account may be given, whatever the setting says.
LOGIN_FAILURE_CEILING = 100
#: The most clock difference an ID token's validity is read with, in seconds, whatever the setting says.
OIDC_LEEWAY_CEILING_SECONDS = 120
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
    "breached_passwords": None,
    "revocation_journal": None,
    "token_default_days": 30,
    "token_max_days": TOKEN_LIFETIME_CEILING_DAYS,
    "deactivated_retention_days": 90,
    "decision_log_retention_days": 180,
    "revocation_journal_retention_days": None,
    "declared_backup_retention_days": None,
    "initial_password": "refused",
    "invite_hours": INVITATION_LINK.default,
    "reset_minutes": RESET_LINK.default,
    "password_login": "everyone",
    "break_glass_logins": [],
    "oidc_issuer": None,
    "oidc_client_id": None,
    "oidc_label": "Single sign-on",
    "oidc_scopes": ["openid", "profile", "email"],
    "oidc_groups_claim": "groups",
    "oidc_required_acr": [],
    "oidc_required_amr": [],
    "oidc_group_mapping": {},
    "oidc_may_grant_system_administration": False,
    "oidc_leeway_seconds": 120,
    "mcp_oauth": True,
    "mcp_oauth_access_minutes": 60,
    "mcp_oauth_refresh_days": 30,
    "mcp_oauth_dynamic_registration": True,
    "mcp_oauth_redirect_hosts": [],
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
    #: A directory of k-anonymity range files of breached passwords; None checks none.
    breached_passwords: str | None
    revocation_journal: str | None
    token_default_days: int
    token_max_days: int
    deactivated_retention_days: int
    #: How long the decision log keeps a decision and a day's read counts.
    decision_log_retention_days: int
    #: [Q-B] Per deployment. None means "as long as the declared backup retention".
    revocation_journal_retention_days: int | None
    declared_backup_retention_days: int | None
    #: `break_glass`: only the accounts in `break_glass_logins` log in with a password; everyone else
    #: comes through the identity provider.
    password_login: PasswordLogin = "everyone"
    break_glass_logins: tuple[str, ...] = ()
    #: The identity provider's issuer, whose `/.well-known/openid-configuration` is read. None: no single
    #: sign-on.
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    #: What the login page calls it.
    oidc_label: str = "Single sign-on"
    oidc_scopes: tuple[str, ...] = ("openid", "profile", "email")
    #: The claim of the ID token that lists the user's groups at the provider.
    oidc_groups_claim: str = "groups"
    #: A value of that claim → the name of the local group it puts the account in.
    oidc_group_mapping: tuple[tuple[str, str], ...] = ()
    #: Whether a mapped group that holds the system-administrator role may be entered through the provider.
    oidc_may_grant_system_administration: bool = False
    oidc_leeway_seconds: int = OIDC_LEEWAY_CEILING_SECONDS
    #: The authentication context classes (`acr`) an ID token must name one of; empty asks for none.
    oidc_required_acr: tuple[str, ...] = ()
    #: The authentication methods (`amr`) an ID token must list one of, `mfa` for example; empty asks for none.
    oidc_required_amr: tuple[str, ...] = ()
    #: Whether MCP clients may obtain tokens by OAuth. It takes effect under `transport: https` only.
    mcp_oauth: bool = True
    mcp_oauth_access_seconds: int = 3600
    mcp_oauth_refresh_seconds: int = 30 * 86400
    #: Whether an MCP client may register itself; without it, a client names itself by a metadata document.
    mcp_oauth_dynamic_registration: bool = True
    #: The hosts a client may be sent back to besides the user's own machine; empty: any host over HTTPS.
    mcp_oauth_redirect_hosts: tuple[str, ...] = ()
    #: How long a link that sets a new account's first password stays usable, and one that resets a password.
    invite_seconds: int = INVITATION_LINK.seconds(INVITATION_LINK.default)
    #: Whether an account may be created with a password its creator chose. Its holder must then replace
    #: it before doing anything else.
    initial_password_allowed: bool = False
    reset_seconds: int = RESET_LINK.seconds(RESET_LINK.default)

    @property
    def required(self) -> bool:
        return self.mode == "required"

    @property
    def public_host(self) -> str | None:
        """The host name of `public_origin`: what browsers reach this deployment by; None where none is stated."""
        return urlsplit(self.public_origin).hostname if self.public_origin else None

    @property
    def serves_mcp_oauth(self) -> bool:
        """An authorization server's endpoints are served over HTTPS or not at all: a code or a token
        crossing a network in clear is a credential anyone on that network can take."""
        return self.required and self.transport == "https" and self.mcp_oauth

    @property
    def single_sign_on(self) -> bool:
        return self.required and self.oidc_issuer is not None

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


def _link_validity(section: dict[str, object], key: str, held_to: ValidityRange) -> int:
    """The setting's link validity in seconds; refused, naming the range, outside it."""
    value = _positive(section, key)
    if refusal := held_to.refusal(value):
        raise AuthSettingsInvalid(f"auth.{key}: {refusal}")
    return held_to.seconds(value)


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


def _flag(section: dict[str, object], key: str) -> bool:
    value = section[key]
    if not isinstance(value, bool):
        raise AuthSettingsInvalid(f"auth.{key} must be true or false; it is {value!r}.")
    return value


def _text_pairs(section: dict[str, object], key: str) -> tuple[tuple[str, str], ...]:
    value = section[key]
    if not isinstance(value, dict) or not all(
        isinstance(name, str) and isinstance(target, str) and name.strip() and target.strip()
        for name, target in value.items()
    ):
        raise AuthSettingsInvalid(f"auth.{key} must map texts to texts; it is {value!r}.")
    return tuple(sorted((name.strip(), target.strip()) for name, target in value.items()))


def _issuer(section: dict[str, object], client_id: str | None) -> str | None:
    """The provider's issuer, without a trailing slash. With an issuer a client id is needed, and the
    other way round: half a configuration must not read as "no single sign-on"."""
    stated = _optional_text(section, "oidc_issuer")
    if (stated is None) != (client_id is None):
        raise AuthSettingsInvalid("auth.oidc_issuer and auth.oidc_client_id are stated together or not at all.")
    if stated is None:
        return None
    parts = urlsplit(stated)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.query or parts.fragment:
        raise AuthSettingsInvalid(f"auth.oidc_issuer must be the provider's issuer URL; it is {stated!r}.")
    return stated.rstrip("/")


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
    unread = refusal_of_unknown("auth", stated, _DEFAULTS)
    if unread is not None:
        raise AuthSettingsInvalid(unread)
    section = {**_DEFAULTS, **stated}
    mode = cast(AuthMode, _choice(section, "mode", ("none", "required")))
    transport = cast(Transport, _choice(section, "transport", ("http", "https")))
    token_max_days = _positive(section, "token_max_days", ceiling=TOKEN_LIFETIME_CEILING_DAYS)
    client_id = _optional_text(section, "oidc_client_id")
    password_login = cast(PasswordLogin, _choice(section, "password_login", ("everyone", "break_glass")))
    break_glass = _texts(section, "break_glass_logins")
    issuer = _issuer(section, client_id)
    if password_login == "break_glass" and (issuer is None or not break_glass):
        raise AuthSettingsInvalid(
            "auth.password_login: break_glass needs an identity provider (auth.oidc_issuer) for everyone else "
            "and at least one name in auth.break_glass_logins, or nobody could log in when the provider is down."
        )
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
        breached_passwords=_optional_text(section, "breached_passwords"),
        revocation_journal=_optional_text(section, "revocation_journal"),
        token_default_days=min(_positive(section, "token_default_days"), token_max_days),
        token_max_days=token_max_days,
        deactivated_retention_days=_positive(section, "deactivated_retention_days"),
        decision_log_retention_days=_positive(section, "decision_log_retention_days"),
        revocation_journal_retention_days=_optional_positive(section, "revocation_journal_retention_days"),
        declared_backup_retention_days=_optional_positive(section, "declared_backup_retention_days"),
        password_login=password_login,
        break_glass_logins=break_glass,
        oidc_issuer=issuer,
        oidc_client_id=client_id,
        oidc_label=_optional_text(section, "oidc_label") or "Single sign-on",
        oidc_scopes=_texts(section, "oidc_scopes"),
        oidc_groups_claim=_optional_text(section, "oidc_groups_claim") or "groups",
        oidc_group_mapping=_text_pairs(section, "oidc_group_mapping"),
        oidc_may_grant_system_administration=_flag(section, "oidc_may_grant_system_administration"),
        oidc_leeway_seconds=_positive(section, "oidc_leeway_seconds", ceiling=OIDC_LEEWAY_CEILING_SECONDS),
        oidc_required_acr=_texts(section, "oidc_required_acr"),
        oidc_required_amr=_texts(section, "oidc_required_amr"),
        mcp_oauth=_flag(section, "mcp_oauth"),
        mcp_oauth_access_seconds=_positive(section, "mcp_oauth_access_minutes", ceiling=24 * 60) * 60,
        mcp_oauth_refresh_seconds=_positive(section, "mcp_oauth_refresh_days", ceiling=90) * 86400,
        mcp_oauth_dynamic_registration=_flag(section, "mcp_oauth_dynamic_registration"),
        mcp_oauth_redirect_hosts=tuple(host.lower() for host in _texts(section, "mcp_oauth_redirect_hosts")),
        initial_password_allowed=_choice(section, "initial_password", ("refused", "allowed")) == "allowed",
        invite_seconds=_link_validity(section, "invite_hours", INVITATION_LINK),
        reset_seconds=_link_validity(section, "reset_minutes", RESET_LINK),
    )
