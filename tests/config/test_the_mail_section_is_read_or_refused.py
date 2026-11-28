"""The `mail:` settings section: no server means no mail, and a server is reached encrypted or on the loopback."""

from __future__ import annotations

import pytest

from src.config import settings
from src.config.mail_settings import MailSettingsInvalid, mail_settings, mail_settings_from

_SERVER = {"host": "smtp.example.org", "from": "architecture@example.org"}


def test_a_deployment_that_states_no_server_sends_no_mail(monkeypatch: pytest.MonkeyPatch) -> None:
    for document in ({}, {"mail": {}}):
        monkeypatch.setattr(settings, "load_settings", lambda document=document: document)
        assert mail_settings() is None


def test_a_server_is_reached_with_starttls_on_the_submission_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "load_settings", lambda: {"mail": _SERVER})

    read = mail_settings()

    assert read is not None
    assert (read.host, read.port, read.security, read.sender) == (
        "smtp.example.org", 587, "starttls", "architecture@example.org",
    )
    assert read.username is None and read.timeout_seconds == 10


def test_each_way_of_securing_has_its_port_and_a_stated_port_wins() -> None:
    implicit = mail_settings_from({**_SERVER, "security": "tls"})
    stated = mail_settings_from({**_SERVER, "security": "tls", "port": 2465})

    assert implicit is not None and implicit.port == 465
    assert stated is not None and stated.port == 2465


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1", "[::1]"])
def test_an_unencrypted_connection_is_accepted_on_the_loopback(host: str) -> None:
    read = mail_settings_from({**_SERVER, "host": host, "security": "none"})

    assert read is not None and (read.security, read.port) == ("none", 25)


@pytest.mark.parametrize("host", ["smtp.example.org", "10.0.0.5", "localhost.example.org", "0.0.0.0"])
def test_an_unencrypted_connection_to_anywhere_else_is_refused(host: str) -> None:
    with pytest.raises(MailSettingsInvalid, match="loopback"):
        mail_settings_from({**_SERVER, "host": host, "security": "none"})


@pytest.mark.parametrize(
    "stated",
    [
        {"host": "smtp.example.org"},
        {**_SERVER, "from": "not an address"},
        {**_SERVER, "from": "a@b@c"},
        {**_SERVER, "security": "ssl"},
        {**_SERVER, "port": 0},
        {**_SERVER, "port": "587"},
        {**_SERVER, "timeout_seconds": 0},
        {**_SERVER, "username": "robot\nBcc: someone@example.org"},
        {**_SERVER, "password": "in the document"},
        {**_SERVER, "verify": False},
        {"from": "architecture@example.org"},
    ],
)
def test_what_cannot_be_acted_on_is_refused(stated: dict[str, object]) -> None:
    with pytest.raises(MailSettingsInvalid):
        mail_settings_from(stated)


def test_a_section_that_is_not_one_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "load_settings", lambda: {"mail": "smtp.example.org"})

    with pytest.raises(MailSettingsInvalid):
        mail_settings()


def test_one_attempt_never_waits_longer_than_half_a_minute() -> None:
    read = mail_settings_from({**_SERVER, "timeout_seconds": 300})

    assert read is not None and read.timeout_seconds == 30


class TestTemplates:
    def test_a_file_is_read_from_beside_the_settings_document_unless_its_path_is_absolute(
        self, tmp_path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "settings_document_path", lambda: tmp_path / "config" / "settings.yaml")
        elsewhere = tmp_path / "elsewhere" / "reset.txt"

        stated = {"invitation": "mail/invitation.txt", "reset": str(elsewhere)}

        read = mail_settings_from({**_SERVER, "templates": stated})

        assert read is not None
        assert dict(read.templates) == {
            "invitation": tmp_path / "config" / "mail" / "invitation.txt", "reset": elsewhere,
        }

    def test_none_is_stated_by_default(self) -> None:
        read = mail_settings_from(_SERVER)

        assert read is not None and read.templates == ()

    @pytest.mark.parametrize(
        "templates",
        [{"welcome": "w.txt"}, {"invitation": ""}, {"invitation": 3}, "invitation.txt", ["invitation.txt"]],
    )
    def test_a_message_there_is_not_and_a_value_that_is_no_path_are_refused(self, templates: object) -> None:
        with pytest.raises(MailSettingsInvalid, match="templates|must be a text"):
            mail_settings_from({**_SERVER, "templates": templates})

    def test_templates_without_a_server_are_refused(self) -> None:
        with pytest.raises(MailSettingsInvalid, match="mail.host"):
            mail_settings_from({"templates": {"invitation": "invitation.txt"}})
