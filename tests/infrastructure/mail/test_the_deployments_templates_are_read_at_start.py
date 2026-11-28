"""A deployment's own mail templates are read when the backend starts, and a mistake in one stops it."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import settings
from src.infrastructure.identity.deployment import open_mail
from src.infrastructure.identity.runtime import AccessUnavailable

_SERVER = {"host": "smtp.example.org", "from": "architecture@example.org"}


@pytest.fixture
def configure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(settings, "settings_document_path", lambda: tmp_path / "settings.yaml")
    monkeypatch.delenv("ARCH_MAIL_PASSWORD_FILE", raising=False)

    def apply(**mail: object) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: {"mail": mail} if mail else {})

    return apply


def test_a_deployment_that_states_no_server_has_the_mailer_that_sends_nothing(configure) -> None:  # type: ignore[no-untyped-def]
    configure()

    mailer, templates = open_mail()

    assert not mailer.sends and templates.stated == {}


def test_the_deployments_wording_replaces_the_built_in_one(configure, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "invitation.txt").write_text("Subject: Willkommen\n\nHallo {name}: {link}\n", encoding="utf-8")
    configure(**_SERVER, templates={"invitation": "invitation.txt"})

    mailer, templates = open_mail()

    assert mailer.sends
    assert templates.of("invite").subject == "Willkommen"
    assert "password reset was asked" in templates.of("reset").body


@pytest.mark.parametrize(
    ("text", "named"),
    [("Subject: Hello\n\n{link} {password}\n", "{password}"), ("Subject: Hello\n\nWelcome.\n", "{link} is missing")],
)
def test_a_template_with_a_mistake_stops_the_start_naming_the_setting_and_the_file(  # type: ignore[no-untyped-def]
    configure, tmp_path: Path, text: str, named: str,
) -> None:
    (tmp_path / "reset.txt").write_text(text, encoding="utf-8")
    configure(**_SERVER, templates={"reset": "reset.txt"})

    with pytest.raises(AccessUnavailable) as refused:
        open_mail()

    said = str(refused.value)
    assert "mail.templates.reset" in said and str(tmp_path / "reset.txt") in said and named in said


def test_a_template_that_is_not_there_stops_the_start(configure, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    configure(**_SERVER, templates={"invitation": "missing.txt"})

    with pytest.raises(AccessUnavailable, match="mail.templates.invitation.*cannot be read"):
        open_mail()


def test_a_section_that_cannot_be_acted_on_stops_the_start(configure) -> None:  # type: ignore[no-untyped-def]
    configure(host="smtp.example.org")

    with pytest.raises(AccessUnavailable, match="mail.from"):
        open_mail()
