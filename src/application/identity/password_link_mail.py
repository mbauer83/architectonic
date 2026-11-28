"""What the message that carries a password link says.

Plain text, and nothing the reader has to trust the sender for: it names the deployment by the address
the link itself points at, says how long the link lasts and that it works once, and what to do with a
message nobody asked for. It never greets by anything but the login name — the display name is the
account holder's own text, and a message is not the place to repeat it to whoever reads the mailbox.
"""

from __future__ import annotations

from src.application.identity.records import LinkKind
from src.application.mail import Message

#: Where the page that sets a password is, under the deployment's public origin. The secret follows as the
#: fragment, which a browser sends to no server and puts in no `Referer`.
SET_PASSWORD_PATH = "/access/set-password"

_SUBJECTS: dict[LinkKind, str] = {
    "invite": "Your account at {host}: set your password",
    "reset": "Reset your password at {host}",
}
_OPENINGS: dict[LinkKind, str] = {
    "invite": "An account with the login name {login} was created for you at {origin}.",
    "reset": "A password reset was asked for the account {login} at {origin}.",
}
_CLOSINGS: dict[LinkKind, str] = {
    "invite": "If you did not expect this message, you can ignore it; the account cannot be used without a password.",
    "reset": "If you did not ask for this, you can ignore the message; your password stays as it is.",
}
_BODY = """{opening}

Open this link to choose your password:

{link}

The link works once and for {lasting}. Nobody else should be given it.

{closing}
"""


def link_address(public_origin: str, secret: str) -> str:
    return f"{public_origin}{SET_PASSWORD_PATH}#{secret}"


def _lasting(seconds: int) -> str:
    hours, minutes = divmod(seconds // 60, 60)
    if hours and not minutes:
        return "1 hour" if hours == 1 else f"{hours} hours"
    total = hours * 60 + minutes
    return "1 minute" if total == 1 else f"{total} minutes"


def link_message(kind: LinkKind, *, public_origin: str, secret: str, login: str, lasts_seconds: int) -> Message:
    names = {"origin": public_origin, "host": public_origin.partition("://")[2], "login": login}
    return Message(
        subject=_SUBJECTS[kind].format_map(names),
        body=_BODY.format(
            opening=_OPENINGS[kind].format_map(names), link=link_address(public_origin, secret),
            lasting=_lasting(lasts_seconds), closing=_CLOSINGS[kind],
        ),
    )
