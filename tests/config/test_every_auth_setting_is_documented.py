"""Every `auth.*` setting the backend reads is on the access-configuration page, with its default. [D.9]

The page is where an operator decides who reaches a deployment. A setting that is read but not written
down there is one they cannot know to set — and for `auth.client_networks` or `auth.trusted_proxies`,
one whose default they cannot check.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.config import auth_settings
from src.config.allowed_hosts import ENV_ALLOWED_HOSTS

PAGE = Path(__file__).resolve().parents[2] / "docs" / "reference" / "access-configuration.md"
_ROW = re.compile(r"^\| `auth\.(?P<key>[a-z_]+)` \| (?P<default>[^|]*) \|", re.MULTILINE)


def _documented() -> dict[str, str]:
    return {row["key"]: row["default"].strip() for row in _ROW.finditer(PAGE.read_text(encoding="utf-8"))}


def test_every_setting_the_section_reads_has_a_row() -> None:
    assert set(auth_settings._DEFAULTS) - set(_documented()) == set()


def test_no_row_describes_a_setting_nothing_reads() -> None:
    assert set(_documented()) - set(auth_settings._DEFAULTS) == set()


@pytest.mark.parametrize(
    "key", sorted(key for key, value in auth_settings._DEFAULTS.items() if isinstance(value, (int, str)))
)
def test_a_stated_default_is_the_one_the_code_applies(key: str) -> None:
    assert _documented()[key] == f"`{auth_settings._DEFAULTS[key]}`"


def test_the_settings_outside_the_section_that_decide_who_connects_are_on_the_same_page() -> None:
    page = PAGE.read_text(encoding="utf-8")

    assert ENV_ALLOWED_HOSTS in page
    assert "--allow-remote-without-auth" in page
    assert "backend.allow_remote_without_auth" in page
    assert "arch-backend --host" in page
