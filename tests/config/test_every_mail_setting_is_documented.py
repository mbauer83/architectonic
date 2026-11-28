"""Every `mail.*` setting the backend reads is on the access-configuration page, with its default."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.config import mail_settings
from src.config.secret_files import secret_file_variable
from src.infrastructure.mail.smtp_mailer import MAIL_PASSWORD_VARIABLE

PAGE = Path(__file__).resolve().parents[2] / "docs" / "reference" / "access-configuration.md"
_ROW = re.compile(r"^\| `mail\.(?P<key>[a-z_]+)` \| (?P<default>[^|]*) \|", re.MULTILINE)


def _documented() -> dict[str, str]:
    return {row["key"]: row["default"].strip() for row in _ROW.finditer(PAGE.read_text(encoding="utf-8"))}


def test_the_rows_are_the_settings_the_section_reads() -> None:
    assert set(_documented()) == set(mail_settings._DEFAULTS)


@pytest.mark.parametrize(
    "key", sorted(key for key, value in mail_settings._DEFAULTS.items() if isinstance(value, (int, str)))
)
def test_a_stated_default_is_the_one_the_code_applies(key: str) -> None:
    assert _documented()[key] == f"`{mail_settings._DEFAULTS[key]}`"


def test_the_page_says_how_the_password_is_given_and_what_the_ceiling_is() -> None:
    page = PAGE.read_text(encoding="utf-8")

    assert secret_file_variable(MAIL_PASSWORD_VARIABLE) in page
    assert f"At most {mail_settings.TIMEOUT_CEILING_SECONDS}." in page
