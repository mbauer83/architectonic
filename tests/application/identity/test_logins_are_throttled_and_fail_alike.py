"""Login throttling and generic failures (acceptance 1.3)."""

from __future__ import annotations

from pathlib import Path

from src.application.identity.accounts import disable_account
from src.application.identity.context import IdentityPeriods
from src.application.identity.sessions import log_in
from tests.support.identity_fixtures import NOW, PASSWORD, CountingHasher, account, identity_in

_PERIODS = IdentityPeriods(login_failure_limit=3, login_lock_seconds=900)


def _hasher(identity) -> CountingHasher:  # type: ignore[no-untyped-def]
    return identity.hasher  # type: ignore[no-any-return]


def test_the_attempt_after_the_limit_is_refused_without_checking_the_password(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    for attempt in range(3):
        assert log_in(identity, login="ada", password="wrong", now=NOW + attempt) is None
    checked = _hasher(identity).verifications

    refused = log_in(identity, login="ada", password=PASSWORD, now=NOW + 10)

    assert refused is None, "the right password is refused too while the account is locked"
    assert _hasher(identity).verifications == checked, "the password was not checked"


def test_the_lock_lifts_after_its_period_and_a_success_clears_the_count(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    for attempt in range(3):
        log_in(identity, login="ada", password="wrong", now=NOW + attempt)

    assert log_in(identity, login="ada", password=PASSWORD, now=NOW + 2 + 899) is None
    assert log_in(identity, login="ada", password=PASSWORD, now=NOW + 2 + 900) is not None
    # Cleared: two more failures do not lock an account that had three before the success.
    for attempt in range(2):
        log_in(identity, login="ada", password="wrong", now=NOW + 2000 + attempt)
    assert log_in(identity, login="ada", password=PASSWORD, now=NOW + 2010) is not None


def test_a_failure_while_the_lock_has_lifted_locks_again_at_once(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    for attempt in range(3):
        log_in(identity, login="ada", password="wrong", now=NOW + attempt)

    assert log_in(identity, login="ada", password="wrong", now=NOW + 1000) is None
    assert log_in(identity, login="ada", password=PASSWORD, now=NOW + 1001) is None


def test_one_account_being_locked_does_not_lock_another(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=_PERIODS)
    account(identity, "ada")
    account(identity, "grace")
    for attempt in range(3):
        log_in(identity, login="ada", password="wrong", now=NOW + attempt)

    assert log_in(identity, login="grace", password=PASSWORD, now=NOW + 5) is not None


def test_an_unknown_account_and_a_wrong_password_fail_alike_and_cost_alike(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")

    before = _hasher(identity).verifications
    wrong_password = log_in(identity, login="ada", password="wrong", now=NOW)
    cost_of_wrong_password = _hasher(identity).verifications - before
    unknown_account = log_in(identity, login="nobody", password="wrong", now=NOW)
    cost_of_unknown_account = _hasher(identity).verifications - before - cost_of_wrong_password

    assert wrong_password is None and unknown_account is None
    assert cost_of_wrong_password == cost_of_unknown_account == 1


def test_a_disabled_account_fails_like_an_unknown_one(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    disable_account(identity, ada.id, now=NOW)

    before = _hasher(identity).verifications
    assert log_in(identity, login="ada", password=PASSWORD, now=NOW + 1) is None
    assert _hasher(identity).verifications - before == 1


def test_an_expired_account_cannot_log_in(tmp_path: Path) -> None:
    from src.application.identity.accounts import create_account

    identity = identity_in(tmp_path)
    create_account(identity, login="auditor", password=PASSWORD, expires_at=NOW + 100, actor="test", now=NOW)

    assert log_in(identity, login="auditor", password=PASSWORD, now=NOW + 99) is not None
    assert log_in(identity, login="auditor", password=PASSWORD, now=NOW + 100) is None


def test_a_hash_made_under_older_parameters_is_replaced_at_login(tmp_path: Path) -> None:
    import sqlite3

    identity = identity_in(tmp_path)
    account(identity, "ada")
    path = tmp_path / "identity" / "identity.sqlite3"
    with sqlite3.connect(path) as raw:
        raw.execute("UPDATE accounts SET password_hash = ?", (f"old:{PASSWORD}",))

    assert log_in(identity, login="ada", password=PASSWORD, now=NOW) is not None
    with sqlite3.connect(path) as raw:
        assert raw.execute("SELECT password_hash FROM accounts").fetchone()[0] == f"hashed:{PASSWORD}"
