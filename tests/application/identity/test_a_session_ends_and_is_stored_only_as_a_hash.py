"""Browser sessions (acceptance 1.2, C16): expiry, rotation, and what a copy of the store is worth."""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

from src.application.identity.context import IdentityPeriods
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in, log_out, principal_of_session
from tests.support.identity_fixtures import NOW, PASSWORD, account, identity_in

_PERIODS = IdentityPeriods(session_idle_seconds=30 * 60, session_absolute_seconds=12 * 3600)


def test_a_login_gives_a_session_for_that_account(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    logged_in = log_in(identity, login="ada", password=PASSWORD, now=NOW)

    assert isinstance(logged_in, LoggedIn)
    assert logged_in.principal.id == ada.id and logged_in.principal.in_session
    assert principal_of_session(identity, logged_in.session_id, now=NOW + 5) == logged_in.principal


def test_the_login_name_is_matched_without_regard_to_case(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "Ada")

    assert isinstance(log_in(identity, login=" ADA ", password=PASSWORD, now=NOW), LoggedIn)


def test_a_session_ends_when_idle_too_long(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]

    assert principal_of_session(identity, session_id, now=NOW + 29 * 60) is not None
    # Seen at 29 minutes, so idle is counted from there.
    assert principal_of_session(identity, session_id, now=NOW + 58 * 60) is not None
    assert principal_of_session(identity, session_id, now=NOW + 58 * 60 + 30 * 60) is None
    # Ended, not merely refused at that moment: an earlier clock does not bring it back.
    assert principal_of_session(identity, session_id, now=NOW + 58 * 60) is None


def test_a_session_ends_at_its_absolute_age_however_busy(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]

    for minutes in range(20, 12 * 60, 20):
        assert principal_of_session(identity, session_id, now=NOW + minutes * 60) is not None, minutes
    assert principal_of_session(identity, session_id, now=NOW + 12 * 3600) is None


def test_logging_in_again_ends_the_session_the_browser_held(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")
    first = log_in(identity, login="ada", password=PASSWORD, now=NOW)
    assert isinstance(first, LoggedIn)

    second = log_in(identity, login="ada", password=PASSWORD, replacing_session_id=first.session_id, now=NOW + 1)

    assert isinstance(second, LoggedIn) and second.session_id != first.session_id
    assert principal_of_session(identity, first.session_id, now=NOW + 2) is None
    assert principal_of_session(identity, second.session_id, now=NOW + 2) is not None


def test_a_failed_login_also_ends_the_session_the_browser_held(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")
    first = log_in(identity, login="ada", password=PASSWORD, now=NOW)
    assert isinstance(first, LoggedIn)

    refused = log_in(identity, login="ada", password="wrong", replacing_session_id=first.session_id, now=NOW + 1)
    assert isinstance(refused, LoginRefused)
    assert principal_of_session(identity, first.session_id, now=NOW + 2) is None


def test_logout_ends_the_session(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]

    log_out(identity, session_id)

    assert principal_of_session(identity, session_id, now=NOW + 1) is None


def test_the_store_does_not_hold_the_session_id(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]

    stored = (tmp_path / "identity" / "identity.sqlite3").read_bytes()
    rows = sqlite3.connect(tmp_path / "identity" / "identity.sqlite3").execute("SELECT * FROM sessions").fetchall()

    assert session_id.encode() not in stored
    assert all(session_id not in str(value) for row in rows for value in row)


def test_a_copy_of_the_store_yields_no_usable_session_id(tmp_path: Path) -> None:
    """Whoever holds the file and not the pepper can neither read a session id out of it nor make one that
    the deployment accepts: every value in the `sessions` table, presented as a session id, is refused."""
    identity = identity_in(tmp_path / "live")
    account(identity, "ada")
    assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW), LoggedIn)
    identity.store.close()  # type: ignore[attr-defined]
    shutil.copytree(tmp_path / "live", tmp_path / "copy")

    stolen = sqlite3.connect(tmp_path / "copy" / "identity" / "identity.sqlite3")
    candidates = [str(value) for row in stolen.execute("SELECT * FROM sessions") for value in row]
    reopened = identity_in(tmp_path / "live")

    assert candidates
    assert all(principal_of_session(reopened, candidate, now=NOW + 1) is None for candidate in candidates)


def test_a_session_made_under_another_pepper_is_not_accepted(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, pepper=b"the deployment's pepper")
    account(identity, "ada")
    session_id = log_in(identity, login="ada", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]
    identity.store.close()  # type: ignore[attr-defined]

    elsewhere = identity_in(tmp_path, pepper=b"another pepper")

    assert principal_of_session(elsewhere, session_id, now=NOW + 1) is None
