"""The SMTP mailer: one bounded attempt, encrypted before anything is said, and a failure answered in words.

The server here is a real socket on the loopback speaking enough SMTP for one message, so what is
asserted is what went over the wire.
"""

from __future__ import annotations

import base64
import smtplib
import socket
import socketserver
import ssl
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

from src.application.mail import Message, NoMailer
from src.config.mail_settings import MailSettings
from src.infrastructure.mail.smtp_mailer import SmtpMailer

_MESSAGE = Message("Set your password", "Open the link.\nIt works once.")
_PASSWORD = "the mail server's password"


@dataclass
class _Post:
    """What one loopback mail server was told."""

    port: int = 0
    commands: list[str] = field(default_factory=list)
    letters: list[str] = field(default_factory=list)
    refuses_recipients: bool = False
    refuses_login: bool = False
    extensions: tuple[str, ...] = ("AUTH PLAIN LOGIN",)


def _handler(post: _Post) -> type[socketserver.StreamRequestHandler]:
    class Handler(socketserver.StreamRequestHandler):
        def _say(self, line: str) -> None:
            self.wfile.write(line.encode() + b"\r\n")

        def handle(self) -> None:
            self._say("220 loopback")
            while raw := self.rfile.readline():
                line = raw.decode().rstrip("\r\n")
                post.commands.append(line)
                verb = line.split(" ", 1)[0].upper()
                if verb == "EHLO":
                    self._say("250-loopback")
                    for extension in post.extensions:
                        self._say(f"250-{extension}")
                    self._say("250 OK")
                elif verb == "AUTH":
                    self._say("535 no" if post.refuses_login else "235 welcome")
                elif verb == "RCPT":
                    self._say("550 nobody here" if post.refuses_recipients else "250 OK")
                elif verb == "DATA":
                    self._say("354 go on")
                    lines = []
                    while (part := self.rfile.readline().decode()) not in (".\r\n", ""):
                        lines.append(part)
                    post.letters.append("".join(lines))
                    self._say("250 taken")
                elif verb == "QUIT":
                    self._say("221 bye")
                    return
                else:
                    self._say("250 OK")

    return Handler


@pytest.fixture
def post() -> Iterator[_Post]:
    told = _Post()
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _handler(told)) as server:
        server.daemon_threads = True
        told.port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield told
        finally:
            server.shutdown()
            thread.join(timeout=5)


def _settings(port: int, **stated: Any) -> MailSettings:
    return MailSettings(**{
        "host": "127.0.0.1", "port": port, "security": "none", "sender": "architecture@example.org",
        "username": None, "timeout_seconds": 5, **stated,
    })


def test_a_message_reaches_the_server_from_the_configured_sender(post: _Post) -> None:
    delivery = SmtpMailer(_settings(post.port), password=None).send("ada@example.org", _MESSAGE)

    assert delivery.delivered and delivery.reason is None
    assert any(command.upper().startswith("MAIL FROM:<ARCHITECTURE@EXAMPLE.ORG>") for command in post.commands)
    assert any(command.upper().startswith("RCPT TO:<ADA@EXAMPLE.ORG>") for command in post.commands)
    [letter] = post.letters
    assert "Subject: Set your password" in letter and "To: ada@example.org" in letter
    assert "Open the link." in letter and "It works once." in letter
    assert not any(command.upper().startswith("AUTH") for command in post.commands)


def test_the_server_is_logged_in_to_where_a_user_name_is_configured(post: _Post) -> None:
    delivery = SmtpMailer(_settings(post.port, username="robot"), password=_PASSWORD).send("ada@example.org", _MESSAGE)

    assert delivery.delivered
    [login] = [command for command in post.commands if command.upper().startswith("AUTH")]
    assert base64.b64decode(login.split(" ")[2]) == f"\0robot\0{_PASSWORD}".encode()
    assert post.commands.index(login) < next(
        index for index, command in enumerate(post.commands) if command.upper().startswith("MAIL")
    )


def test_a_user_name_without_a_password_is_refused_when_the_mailer_is_made() -> None:
    with pytest.raises(ValueError, match="ARCH_MAIL_PASSWORD_FILE"):
        SmtpMailer(_settings(25, username="robot"), password=None)


def test_a_refused_address_is_answered_not_raised(post: _Post) -> None:
    post.refuses_recipients = True

    delivery = SmtpMailer(_settings(post.port), password=None).send("ada@example.org", _MESSAGE)

    assert not delivery.delivered and delivery.reason == "The mail server refused the address."
    assert post.letters == []


def test_a_refused_login_is_answered_without_the_password(post: _Post) -> None:
    post.refuses_login = True

    delivery = SmtpMailer(_settings(post.port, username="robot"), password=_PASSWORD).send("ada@example.org", _MESSAGE)

    assert not delivery.delivered and delivery.reason is not None
    assert _PASSWORD not in delivery.reason and "robot" not in delivery.reason
    assert post.letters == []


def test_a_server_that_is_not_there_is_answered_not_raised() -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        closed_port = taken.getsockname()[1]

    delivery = SmtpMailer(_settings(closed_port), password=None).send("ada@example.org", _MESSAGE)

    assert not delivery.delivered and delivery.reason is not None and "could not be reached" in delivery.reason


@pytest.mark.parametrize(
    "address",
    ["ada@example.org\nBcc: eve@example.org", "ada@example.org\r\nRCPT TO:<eve@example.org>", "ada", "",
     "ada@example.org, eve@example.org", "ada @example.org", "<ada@example.org>"],
)
def test_an_address_that_is_not_one_address_is_never_sent_to(post: _Post, address: str) -> None:
    delivery = SmtpMailer(_settings(post.port), password=None).send(address, _MESSAGE)

    assert not delivery.delivered
    assert post.commands == [] and post.letters == []


def test_a_subject_cannot_start_a_header_of_its_own(post: _Post) -> None:
    forged = Message("Hello\nBcc: eve@example.org", "text")

    delivery = SmtpMailer(_settings(post.port), password=None).send("ada@example.org", forged)

    assert not delivery.delivered
    assert post.commands == [] and post.letters == []


def test_nothing_is_said_to_a_server_that_does_not_encrypt_when_encryption_is_configured(post: _Post) -> None:
    mailer = SmtpMailer(_settings(post.port, security="starttls", username="robot"), password=_PASSWORD)

    delivery = mailer.send("ada@example.org", _MESSAGE)

    assert not delivery.delivered
    spoken = [command.split(" ", 1)[0].upper() for command in post.commands]
    assert "AUTH" not in spoken and "MAIL" not in spoken and post.letters == []


class _Recorded:
    """A stand-in for smtplib's connection that records the order of what it is asked."""

    asked: list[tuple[str, Any]] = []

    def __init__(self, host: str, port: int, **given: Any) -> None:
        type(self).asked.append(("connect", {"host": host, "port": port, **given}))

    def starttls(self, *, context: ssl.SSLContext) -> None:
        type(self).asked.append(("starttls", context))

    def login(self, user: str, password: str) -> None:
        type(self).asked.append(("login", user))

    def send_message(self, letter: Any, **given: Any) -> None:
        type(self).asked.append(("send", given))

    def close(self) -> None: ...

    def __enter__(self) -> _Recorded:
        return self

    def __exit__(self, *_: object) -> None: ...


def _verifies(context: ssl.SSLContext) -> bool:
    return context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_starttls_verifies_the_server_before_the_password_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_Recorded, "asked", [])
    monkeypatch.setattr(smtplib, "SMTP", _Recorded)
    settings = _settings(587, host="smtp.example.org", security="starttls", username="robot")

    delivery = SmtpMailer(settings, password=_PASSWORD).send("ada@example.org", _MESSAGE)

    assert delivery.delivered
    assert [step for step, _ in _Recorded.asked] == ["connect", "starttls", "login", "send"]
    assert _Recorded.asked[0][1]["timeout"] == 5
    assert _verifies(_Recorded.asked[1][1])


def test_implicit_tls_verifies_the_server_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_Recorded, "asked", [])
    monkeypatch.setattr(smtplib, "SMTP_SSL", _Recorded)
    settings = _settings(465, host="smtp.example.org", security="tls", username="robot")

    delivery = SmtpMailer(settings, password=_PASSWORD).send("ada@example.org", _MESSAGE)

    assert delivery.delivered
    assert [step for step, _ in _Recorded.asked] == ["connect", "login", "send"]
    connection = _Recorded.asked[0][1]
    assert connection["timeout"] == 5 and _verifies(connection["context"])


def test_a_deployment_without_a_server_says_that_nothing_was_sent() -> None:
    mailer = NoMailer()

    delivery = mailer.send("ada@example.org", _MESSAGE)

    assert not mailer.sends and not delivery.delivered and delivery.reason is not None
