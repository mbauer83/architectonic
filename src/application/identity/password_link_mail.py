"""What the message that carries a password link says, and how a deployment says it in its own words.

There are two messages: the invitation to a new account and the reset of an existing one. Each has a
built-in text and can be replaced by a template of the deployment's: a text whose first line is
`Subject: …`, followed by an empty line and the body. A template names what it needs from a fixed set
of placeholders, written in braces:

    {login}       the account's login name
    {name}        the account holder's display name, or the login name where there is none
    {link}        the link that sets the password
    {expires}     how long the link works, in words ("72 hours")
    {deployment}  the address of this deployment, as browsers reach it

A template is checked when it is read, not when the first message is sent: one that names a placeholder
outside the set, that does not put `{link}` in its body — a message that cannot do its one job — or that
puts it in the subject, where mail servers log it, is refused with the placeholder and the place named.

Messages are plain text. A placeholder is replaced by its value and by nothing else: there is no
formatting, no attribute access and no nesting in a template.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from string import Formatter

from src.application.identity.records import LinkKind
from src.application.mail import Message

#: Where the page that sets a password is, under the deployment's public origin. The secret follows as the
#: fragment, which a browser sends to no server and puts in no `Referer`.
SET_PASSWORD_PATH = "/access/set-password"

#: What a template may name, and what each stands for. The documentation lists exactly these.
PLACEHOLDERS: Mapping[str, str] = {
    "login": "the account's login name",
    "name": "the account holder's display name, or the login name where there is none",
    "link": "the link that sets the password",
    "expires": 'how long the link works, in words ("72 hours")',
    "deployment": "the address of this deployment, as browsers reach it",
}
#: The name each message goes by in the settings: `mail.templates.<name>`.
TEMPLATE_NAMES: Mapping[str, LinkKind] = {"invitation": "invite", "reset": "reset"}
_SUBJECT = "Subject:"


class MailTemplateInvalid(ValueError):
    """A deployment's template cannot be used as written."""


@dataclass(frozen=True, slots=True)
class LinkTemplate:
    subject: str
    body: str


def _placeholders_in(text: str, where: str) -> set[str]:
    named: set[str] = set()
    try:
        parsed = list(Formatter().parse(text))
    except ValueError as malformed:
        raise MailTemplateInvalid(
            f"{where}: a brace is not part of a placeholder ({malformed}). Write {{{{ and }}}} for a brace "
            "that is meant as one."
        ) from malformed
    for _, name, spec, conversion in parsed:
        if name is None:
            continue
        if name not in PLACEHOLDERS or spec or conversion:
            written = "{" + name + (f"!{conversion}" if conversion else "") + (f":{spec}" if spec else "") + "}"
            raise MailTemplateInvalid(
                f"{where}: {written} is not a placeholder. The placeholders are "
                + ", ".join("{" + known + "}" for known in PLACEHOLDERS) + "."
            )
        named.add(name)
    return named


def parse_template(text: str, *, source: str) -> LinkTemplate:
    """The template `text` states. `source` is what a refusal calls it: the file's path."""
    first, _, rest = text.replace("\r\n", "\n").partition("\n")
    if not first.startswith(_SUBJECT) or not first[len(_SUBJECT):].strip():
        raise MailTemplateInvalid(f"{source}: the first line is `{_SUBJECT} …`, then an empty line, then the body.")
    if rest.split("\n", 1)[0].strip():
        raise MailTemplateInvalid(f"{source}: the line after the subject is empty; the body starts below it.")
    subject, body = first[len(_SUBJECT):].strip(), rest.strip("\n") + "\n"
    if "link" in _placeholders_in(subject, f"{source}, subject"):
        raise MailTemplateInvalid(
            f"{source}, subject: {{link}} belongs in the body. A subject is logged by every mail server it passes."
        )
    if "link" not in _placeholders_in(body, f"{source}, body"):
        raise MailTemplateInvalid(f"{source}, body: {{link}} is missing, so the message would carry no link.")
    return LinkTemplate(subject, body)


_INVITATION = """Subject: Your account at {deployment}: set your password

An account with the login name {login} was created for you at {deployment}.

Open this link to choose your password:

{link}

The link works once and for {expires}. Nobody else should be given it.

If you did not expect this message, you can ignore it; the account cannot be used without a password.
"""
_RESET = """Subject: Reset your password at {deployment}

A password reset was asked for the account {login} at {deployment}.

Open this link to choose a new password:

{link}

The link works once and for {expires}. Nobody else should be given it.

If you did not ask for this, you can ignore the message; your password stays as it is.
"""
BUILT_IN: Mapping[LinkKind, LinkTemplate] = {
    "invite": parse_template(_INVITATION, source="the built-in invitation"),
    "reset": parse_template(_RESET, source="the built-in reset"),
}


@dataclass(frozen=True, slots=True)
class LinkTemplates:
    """The text of each message: the deployment's where it states one, the built-in otherwise."""

    stated: Mapping[LinkKind, LinkTemplate] = field(default_factory=dict)

    def of(self, kind: LinkKind) -> LinkTemplate:
        return self.stated.get(kind) or BUILT_IN[kind]


def link_address(public_origin: str, secret: str) -> str:
    return f"{public_origin}{SET_PASSWORD_PATH}#{secret}"


def _lasting(seconds: int) -> str:
    hours, minutes = divmod(seconds // 60, 60)
    if hours and not minutes:
        return "1 hour" if hours == 1 else f"{hours} hours"
    total = hours * 60 + minutes
    return "1 minute" if total == 1 else f"{total} minutes"


def _filled(text: str, values: Mapping[str, str]) -> str:
    return "".join(
        literal + (values[name] if name is not None else "") for literal, name, _, _ in Formatter().parse(text)
    )


def link_message(
    kind: LinkKind, *, public_origin: str, secret: str, login: str, lasts_seconds: int,
    display_name: str | None = None, templates: LinkTemplates = LinkTemplates(),
) -> Message:
    template = templates.of(kind)
    values = {
        "login": login, "name": display_name or login, "link": link_address(public_origin, secret),
        "expires": _lasting(lasts_seconds), "deployment": public_origin,
    }
    # One line whatever a value holds: a name with a line break must not start a header.
    subject = " ".join(_filled(template.subject, values).split())
    return Message(subject=subject, body=_filled(template.body, values))
