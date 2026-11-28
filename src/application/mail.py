"""Sending a person a message: the one port outbound e-mail goes through.

A message is a subject and a plain text. There is no HTML, no attachment and no queue: a use case hands
over one message for one address and hears whether the deployment's mail server took it. Sending is done
after the change it tells about has been committed, never inside it — a mail server that is slow or down
then delays a notice, not a transaction.

A deployment that states no mail server has the mailer that sends nothing and says so. What a use case
does then is its own decision; it is never to pretend the message went.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Message:
    subject: str
    body: str


@dataclass(frozen=True, slots=True)
class Delivery:
    """Whether the mail server accepted the message. Accepted is not read: nothing here can know that."""

    delivered: bool
    #: Why not, in words an administrator can act on. Never a credential and never the message.
    reason: str | None = None


class Mailer(Protocol):
    @property
    def sends(self) -> bool:
        """Whether this deployment has a mail server to hand a message to."""
        ...

    def send(self, to: str, message: Message) -> Delivery: ...


class NoMailer:
    """The mailer of a deployment that states no mail server."""

    sends = False

    def send(self, to: str, message: Message) -> Delivery:
        return Delivery(False, "This deployment has no mail server configured (mail.host).")
