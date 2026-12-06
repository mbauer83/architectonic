"""A password exposed in a breach is refused, looked up offline in range files the operator provides. [B170]

Before, a password passed when it was long enough, not among the bundled common ones and free of context
words, however often it had been exposed elsewhere (ASVS 6.2.12).
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.application.identity.accounts import acceptable_password
from src.application.identity.context import IdentityRefused
from src.config.auth_settings import auth_settings_from
from src.infrastructure.identity.breached_passwords import RangeFiles
from src.infrastructure.identity.deployment import _breached_passwords
from src.infrastructure.identity.runtime import AccessUnavailable
from tests.support.identity_fixtures import identity_in

BREACHED = "violet harbour of nineteen kites"
UNBREACHED = "a lantern under the north bridge"


def _range_files(directory: Path, *passwords: str) -> Path:
    directory.mkdir()
    for password in passwords:
        digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
        with (directory / f"{digest[:5]}.txt").open("a", encoding="ascii") as listed:
            listed.write(f"0000000000000000000000000000000000A:3\r\n{digest[5:]}:42\r\n")
    (directory / "FFFFF.txt").touch()
    return directory


def test_a_listed_password_is_refused_and_another_accepted(tmp_path: Path) -> None:
    identity = replace(identity_in(tmp_path), breached_passwords=RangeFiles(_range_files(tmp_path / "r", BREACHED)))

    with pytest.raises(IdentityRefused) as refused:
        acceptable_password(identity, BREACHED, login="ada", display_name=None)
    acceptable_password(identity, UNBREACHED, login="ada", display_name=None)

    assert refused.value.code == "password_breached"


def test_a_hash_is_matched_whole_and_in_any_case(tmp_path: Path) -> None:
    files = _range_files(tmp_path / "r", BREACHED)
    listed = next(files.glob("[!F]*.txt"))
    listed.write_text(listed.read_text().lower())

    assert RangeFiles(files).contains(BREACHED)
    assert not RangeFiles(files).contains(UNBREACHED)


def test_the_setting_is_read_and_without_it_nothing_is_checked(tmp_path: Path) -> None:
    stated = auth_settings_from({"breached_passwords": str(_range_files(tmp_path / "r", BREACHED))})

    assert isinstance(_breached_passwords(stated), RangeFiles)
    assert _breached_passwords(auth_settings_from({})) is None


@pytest.mark.parametrize("made", [False, True])
def test_a_directory_without_range_files_stops_the_start(tmp_path: Path, made: bool) -> None:
    named = tmp_path / "empty"
    if made:
        named.mkdir()

    with pytest.raises(AccessUnavailable, match="auth.breached_passwords"):
        _breached_passwords(auth_settings_from({"breached_passwords": str(named)}))
