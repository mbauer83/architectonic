"""The `limits:` section of the settings document: how much one caller may ask of a backend that serves accounts.

Two kinds of request are limited. A *heavy* one is an operation the operation catalog declares heavy — graph
traversal, viewpoint execution, rendering, a whole-store check, a bulk write — on REST and MCP alike, and is
limited per principal, both in how many run at once and in how many start in a minute. A *write* is an
operation whose row names a mutation domain, and is limited per credential — per token, or per session for a
browser login — and per account over all its credentials together, so that minting tokens or opening sessions
does not multiply what one account may write.

A step of signing in made by nobody — a login, a password reset asked for or redeemed, a single sign-on,
an OAuth client registering, asking for an authorization or exchanging a token — has no principal to count
against, and is limited per client address and over every address together. What the login page reads, as the
access state, is not counted.

The limits apply only where accounts are served (`auth.mode: required`). A single-user installation is never
limited, whatever this section says. System administrators are limited like everyone else.

A value this module cannot read is refused (`LimitsSettingsInvalid`) rather than replaced by a default.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.config import settings
from src.config.unknown_settings import refusal_of_unknown

_DEFAULTS: dict[str, object] = {
    "heavy_in_flight": 2,
    "heavy_per_minute": 30,
    "writes_per_minute": 120,
    "account_writes_per_minute": 300,
    "address_sign_ins_per_minute": 60,
    "sign_ins_per_minute": 180,
}


class LimitsSettingsInvalid(ValueError):
    """The `limits:` section states something this backend cannot act on."""


@dataclass(frozen=True, slots=True)
class LimitsSettings:
    #: How many heavy operations one principal may have running at once.
    heavy_in_flight: int
    #: How many heavy operations one principal may start in a minute.
    heavy_per_minute: int
    #: How many writes one token, or one browser session, may make in a minute.
    writes_per_minute: int
    #: How many writes one account may make in a minute, over all its tokens and sessions together.
    account_writes_per_minute: int
    #: How many steps of signing in, made before sign-in, one client address may make in a minute.
    address_sign_ins_per_minute: int
    #: How many steps of signing in, made before sign-in, every client address together may make in a minute.
    sign_ins_per_minute: int


def _whole(section: Mapping[str, object], key: str) -> int:
    value = section[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise LimitsSettingsInvalid(f"limits.{key} must be a whole number of at least 1; it is {value!r}.")
    return value


def limits_settings() -> LimitsSettings:
    """The `limits:` section as configured now. Raises `LimitsSettingsInvalid` on a value it cannot act on."""
    # Through the module, so a test that replaces `settings.load_settings` is read here too.
    raw = settings.load_settings().get("limits")
    if raw is None:
        return limits_settings_from({})
    if not isinstance(raw, dict):
        raise LimitsSettingsInvalid(f"limits must be a section of settings (limits.heavy_in_flight, …); it is {raw!r}.")
    return limits_settings_from(raw)


def limits_settings_from(stated: Mapping[str, object]) -> LimitsSettings:
    """The limits a section stating `stated` gives; an empty one is the defaults."""
    unread = refusal_of_unknown("limits", stated, _DEFAULTS)
    if unread is not None:
        raise LimitsSettingsInvalid(unread)
    section = {**_DEFAULTS, **stated}
    return LimitsSettings(
        heavy_in_flight=_whole(section, "heavy_in_flight"),
        heavy_per_minute=_whole(section, "heavy_per_minute"),
        writes_per_minute=_whole(section, "writes_per_minute"),
        account_writes_per_minute=_whole(section, "account_writes_per_minute"),
        address_sign_ins_per_minute=_whole(section, "address_sign_ins_per_minute"),
        sign_ins_per_minute=_whole(section, "sign_ins_per_minute"),
    )
