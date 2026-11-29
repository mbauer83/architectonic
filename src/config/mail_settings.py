"""The `mail:` section of the settings document: the server outbound e-mail is handed to.

Stating no `mail.host` means the deployment sends no mail, and what would have been mailed is handed over
another way. Stating one requires a sender address. The connection is encrypted and the server's
certificate verified; `security: none` is accepted for a server on the loopback only, where there is no
network to read the message or the password from.

The password is never in the settings document: it is given as a file, like the identity pepper.

A value this module cannot read is refused (`MailSettingsInvalid`) rather than replaced by a default.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from src.config import settings
from src.config.unknown_settings import refusal_of_unknown

MailSecurity = Literal["starttls", "tls", "none"]

_DEFAULTS: dict[str, object] = {
    "host": None,
    "port": None,
    "security": "starttls",
    "from": None,
    "username": None,
    "timeout_seconds": 10,
    "templates": {},
}
#: The messages a deployment may word itself, by the name each has under `mail.templates`.
TEMPLATE_NAMES = ("invitation", "reset")
#: The port each way of securing the connection is conventionally served on.
_PORTS: dict[str, int] = {"starttls": 587, "tls": 465, "none": 25}
#: The longest one attempt to hand over a message may take, whatever the setting says: the request that
#: asked for it is waiting.
TIMEOUT_CEILING_SECONDS = 30


class MailSettingsInvalid(ValueError):
    """The `mail:` section states something this backend cannot act on."""


@dataclass(frozen=True, slots=True)
class MailSettings:
    host: str
    port: int
    security: MailSecurity
    #: The address messages are sent from.
    sender: str
    username: str | None
    timeout_seconds: int
    #: Message name → the file holding the deployment's own text for it. A relative path is read from the
    #: directory of the settings document.
    templates: tuple[tuple[str, Path], ...] = ()


def _text(section: Mapping[str, object], key: str) -> str | None:
    value = section[key]
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or any(ord(character) < 32 for character in value):
        raise MailSettingsInvalid(f"mail.{key} must be a text on one line; it is {value!r}.")
    return value.strip()


def _whole(section: Mapping[str, object], key: str, *, most: int) -> int:
    value = section[key]
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= most:
        raise MailSettingsInvalid(f"mail.{key} must be a whole number from 1 to {most}; it is {value!r}.")
    return value


def _templates(section: Mapping[str, object]) -> tuple[tuple[str, Path], ...]:
    stated = section["templates"]
    if not isinstance(stated, dict):
        raise MailSettingsInvalid(f"mail.templates maps a message to a file; it is {stated!r}.")
    unknown = sorted(str(name) for name in stated if name not in TEMPLATE_NAMES)
    if unknown:
        raise MailSettingsInvalid(
            f"mail.templates has no message {', '.join(repr(name) for name in unknown)}; "
            f"the messages are {', '.join(TEMPLATE_NAMES)}."
        )
    files = []
    for name in TEMPLATE_NAMES:
        if name not in stated:
            continue
        path = _text({name: stated[name]}, name)
        if path is None:
            raise MailSettingsInvalid(f"mail.templates.{name} names a file; it is empty.")
        file = Path(path).expanduser()
        files.append((name, file if file.is_absolute() else settings.settings_document_path().parent / file))
    return tuple(files)


def is_loopback(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def mail_settings() -> MailSettings | None:
    """The `mail:` section as configured now; None where the deployment states no mail server."""
    # Through the module, so a test that replaces `settings.load_settings` is read here too.
    raw = settings.load_settings().get("mail")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise MailSettingsInvalid(f"mail must be a section of settings (mail.host, mail.from, …); it is {raw!r}.")
    return mail_settings_from(raw)


def mail_settings_from(stated: Mapping[str, object]) -> MailSettings | None:
    unread = refusal_of_unknown("mail", stated, _DEFAULTS)
    if unread is not None:
        raise MailSettingsInvalid(unread)
    section = {**_DEFAULTS, **stated}
    host = _text(section, "host")
    if host is None:
        if any(value not in (None, {}) for value in stated.values()):
            raise MailSettingsInvalid("mail.host is required to send mail; the section states other settings only.")
        return None
    security = section["security"]
    if security not in _PORTS:
        raise MailSettingsInvalid(f"mail.security must be one of starttls, tls, none; it is {security!r}.")
    if security == "none" and not is_loopback(host):
        raise MailSettingsInvalid(
            f"mail.security: none sends the message and the password in clear, and is accepted for a server on "
            f"the loopback only; mail.host is {host!r}. Use starttls or tls."
        )
    sender = _text(section, "from")
    if sender is None or sender.count("@") != 1 or " " in sender:
        raise MailSettingsInvalid(f"mail.from must be the address messages are sent from; it is {sender!r}.")
    return MailSettings(
        host=host,
        port=_PORTS[cast(str, security)] if section["port"] is None else _whole(section, "port", most=65535),
        security=cast(MailSecurity, security),
        sender=sender,
        username=_text(section, "username"),
        timeout_seconds=min(_whole(section, "timeout_seconds", most=600), TIMEOUT_CEILING_SECONDS),
        templates=_templates(section),
    )
