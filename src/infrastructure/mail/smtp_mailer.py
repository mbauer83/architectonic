"""Handing a message to the deployment's mail server over SMTP.

One attempt, bounded by the configured timeout, on a connection that is encrypted before anything is said
on it: the server's certificate is verified against the system's authorities and its name, and there is
no setting that turns that off. The password is sent only after the connection is encrypted — or to a
server on the loopback, which is the one place `security: none` is accepted.

A failure is answered, not raised: the caller decided what to do without a delivery before it asked.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from src.application.mail import Delivery, Message
from src.config.mail_settings import MailSettings
from src.config.secret_files import read_secret_file, secret_file_variable

logger = logging.getLogger(__name__)

#: The password the mail server asks for. Given as a file only.
MAIL_PASSWORD_VARIABLE = "ARCH_MAIL_PASSWORD"


def read_mail_password() -> str | None:
    return read_secret_file(secret_file_variable(MAIL_PASSWORD_VARIABLE))


def _addressable(address: str) -> bool:
    """One address on one line. A line break would start a header of the sender's choosing."""
    return (
        address.count("@") == 1 and not address.startswith("@") and not address.endswith("@")
        and not any(character.isspace() or ord(character) < 32 or character in ",;<>" for character in address)
    )


class SmtpMailer:
    sends = True

    def __init__(self, settings: MailSettings, *, password: str | None) -> None:
        if settings.username is not None and password is None:
            raise ValueError(
                f"mail.username is set and {secret_file_variable(MAIL_PASSWORD_VARIABLE)} names no file: the "
                "mail server's password is given as a file readable only by the backend's user."
            )
        self._settings = settings
        self._password = password

    def _letter(self, to: str, message: Message) -> EmailMessage:
        letter = EmailMessage()
        letter["From"] = self._settings.sender
        letter["To"] = to
        letter["Subject"] = message.subject
        letter["Date"] = formatdate(localtime=False)
        letter["Message-ID"] = make_msgid(domain=self._settings.sender.rpartition("@")[2])
        # Automatic replies (out-of-office) are not wanted for a message nobody reads the answers to.
        letter["Auto-Submitted"] = "auto-generated"
        letter.set_content(message.body)
        return letter

    def _connected(self) -> smtplib.SMTP:
        settings = self._settings
        if settings.security == "tls":
            return smtplib.SMTP_SSL(
                settings.host, settings.port, timeout=settings.timeout_seconds, context=ssl.create_default_context(),
            )
        server = smtplib.SMTP(settings.host, settings.port, timeout=settings.timeout_seconds)
        if settings.security == "starttls":
            try:
                server.starttls(context=ssl.create_default_context())
            except BaseException:
                server.close()
                raise
        return server

    def send(self, to: str, message: Message) -> Delivery:
        if not _addressable(to):
            return Delivery(False, "The account's e-mail address is not one a message can be sent to.")
        try:
            letter = self._letter(to, message)
        except ValueError:
            return Delivery(False, "The message could not be written: a header would span more than one line.")
        try:
            with self._connected() as server:
                if self._settings.username is not None and self._password is not None:
                    server.login(self._settings.username, self._password)
                server.send_message(letter, from_addr=self._settings.sender, to_addrs=[to])
        except smtplib.SMTPAuthenticationError:
            return self._failed("The mail server refused the configured user name and password.")
        except smtplib.SMTPRecipientsRefused:
            return self._failed("The mail server refused the address.")
        except ssl.SSLError:
            return self._failed(
                "The connection to the mail server could not be secured: its certificate was not accepted.",
            )
        except smtplib.SMTPException as refused:
            return self._failed(f"The mail server did not take the message ({type(refused).__name__}).")
        except OSError as unreachable:
            return self._failed(f"The mail server could not be reached ({type(unreachable).__name__}).")
        return Delivery(True)

    def _failed(self, reason: str) -> Delivery:
        logger.warning("Mail not delivered through %s:%s: %s", self._settings.host, self._settings.port, reason)
        return Delivery(False, reason)
