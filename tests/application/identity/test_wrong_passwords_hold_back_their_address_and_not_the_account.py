"""Wrong passwords are counted for the account and the address they come from.

Counted by account alone, ten wrong passwords from anywhere kept a known login out, its right password
included, and one more after each period kept it out for good: the only system administrator too.
"""

from __future__ import annotations

from pathlib import Path

from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.login_throttle import Throttle
from src.application.identity.records import Account, AddressFailures
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in
from tests.support.identity_fixtures import NOW, PASSWORD, CountingHasher, account, identity_in

_PERIODS = IdentityPeriods(login_failure_limit=3, login_lock_seconds=900)
_HOME, _ELSEWHERE = "192.0.2.10", "203.0.113.5"


def _tried(identity: Identity, password: str, client: str, at: int = NOW) -> LoggedIn | LoginRefused:
    return log_in(identity, login="ada", password=password, client=client, now=at)


def _why_not(identity: Identity, password: str, client: str, at: int) -> str:
    answer = _tried(identity, password, client, at)
    return answer.reason if isinstance(answer, LoginRefused) else "logged in"


def _notices(identity: Identity, reader: Account) -> list[str]:
    with identity.store.reading() as view:
        return [notice.detail for notice in view.notices_unseen_by(reader.id)]


class TestTheHolderIsNotKeptOut:
    def test_the_right_password_signs_in_from_another_address_while_one_is_held_back(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        for attempt in range(3):
            _tried(identity, "wrong", _ELSEWHERE, NOW + attempt)

        held_back = _tried(identity, PASSWORD, _ELSEWHERE, NOW + 5)
        holder = _tried(identity, PASSWORD, _HOME, NOW + 5)

        assert isinstance(held_back, LoginRefused) and held_back.reason == "locked"
        assert isinstance(holder, LoggedIn)

    def test_an_address_held_back_is_not_checked(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        for attempt in range(3):
            _tried(identity, "wrong", _ELSEWHERE, NOW + attempt)
        hasher = identity.hasher
        assert isinstance(hasher, CountingHasher)
        checked = hasher.verifications

        _tried(identity, "wrong", _ELSEWHERE, NOW + 5)

        assert hasher.verifications == checked

    def test_a_login_with_no_address_is_counted_as_one_place(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        for attempt in range(3):
            log_in(identity, login="ada", password="wrong", now=NOW + attempt)

        assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW + 5), LoginRefused)
        assert isinstance(_tried(identity, PASSWORD, _HOME, NOW + 5), LoggedIn)


class TestGuessingFromManyAddressesIsSlowed:
    def test_once_they_gave_twice_the_limit_between_them_each_address_has_one_try_a_period(
        self, tmp_path: Path,
    ) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        for number in range(6):  # six addresses, one wrong password each: twice the limit of three
            assert _why_not(identity, "wrong", f"203.0.113.{number}", NOW + number) == "wrong_password"

        # A seventh address is checked once, and after its one wrong password not again this period.
        assert _why_not(identity, "wrong", "203.0.113.77", NOW + 10) == "wrong_password"
        assert _why_not(identity, "wrong", "203.0.113.77", NOW + 11) == "locked"
        # Without the slowing it would have had three.
        assert _why_not(identity, "wrong", "203.0.113.0", NOW + 12) == "locked"

    def test_the_right_password_still_signs_in_at_the_first_try_from_an_address(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        for number in range(12):
            _tried(identity, "wrong", f"203.0.113.{number}", NOW + number)

        assert isinstance(_tried(identity, PASSWORD, _HOME, NOW + 20), LoggedIn)

    def test_the_slowing_ends_with_the_period(self, tmp_path: Path) -> None:
        throttle = Throttle(limit=3, lock_seconds=900)
        many = [AddressFailures(f"203.0.113.{number}", 1, NOW) for number in range(6)]

        assert throttle.slowed(many, NOW + 899)
        assert not throttle.slowed(many, NOW + 900)
        assert throttle.checks(many, "203.0.113.0", NOW + 900)


class TestWhoIsTold:
    def test_the_holder_is_told_at_their_next_sign_in_how_many_and_from_where(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        account(identity, "ada")
        _tried(identity, "wrong", "203.0.113.1", NOW + 1)
        _tried(identity, "wrong", _ELSEWHERE, NOW + 2)

        told = _tried(identity, PASSWORD, _HOME, NOW + 10)
        again = _tried(identity, PASSWORD, _HOME, NOW + 20)

        assert isinstance(told, LoggedIn) and told.failed_since is not None
        assert (told.failed_since.count, told.failed_since.latest_at, told.failed_since.latest_address) == (
            2, NOW + 2, _ELSEWHERE,
        )
        assert isinstance(again, LoggedIn) and again.failed_since is None, "told once"

    def test_the_administrators_are_told_at_the_limit_and_at_each_doubling_not_at_every_try(
        self, tmp_path: Path,
    ) -> None:
        identity = identity_in(tmp_path, periods=_PERIODS)
        ada = account(identity, "ada")
        for number in range(13):
            _tried(identity, "wrong", f"203.0.113.{number}", NOW + number)

        told = _notices(identity, ada)

        assert [detail.split(" ", 1)[0] for detail in told] == ["3", "6", "12"]
        assert "for ada since it last signed in, the latest from 203.0.113.2." in told[0]
        assert "one try per lock period" not in told[0]
        assert "one try per lock period" in told[1]
