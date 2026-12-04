"""A password is checked while the identity store is free, and only a few are checked at once.

Checking a password is made to be slow. The store is what every request asks who it acts as, so a check made
during a visit to the store kept every signed-in request waiting for it: four anonymous connections trying
to log in took a signed-in read from 23 ms to over a second.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path

from src.application.identity.accounts import disable_account, set_password
from src.application.identity.context import IdentityPeriods
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in, principal_of_session
from src.infrastructure.identity.argon2_hasher import Argon2idHasher
from tests.support.identity_fixtures import NOW, PASSWORD, CountingHasher, account, identity_in

_WAIT = 5.0


@dataclass
class HeldHasher(CountingHasher):
    """A hasher whose verification of `held_password` waits until it is let go, and says when it began."""

    held_password: str = "held"
    began: threading.Event = field(default_factory=threading.Event)
    let_go: threading.Event = field(default_factory=threading.Event)

    def verifies(self, stored_hash: str, password: str) -> bool:
        if password == self.held_password:
            self.began.set()
            assert self.let_go.wait(_WAIT), "the check was never let go"
        return super().verifies(stored_hash, password)


def _held(tmp_path: Path, *, password: str, periods: IdentityPeriods = IdentityPeriods()):  # type: ignore[no-untyped-def]
    identity = identity_in(tmp_path, periods=periods)
    hasher = HeldHasher(held_password=password)
    object.__setattr__(identity, "hasher", hasher)
    return identity, hasher


def _logging_in(identity, password: str, answers: list[object]) -> threading.Thread:  # type: ignore[no-untyped-def]
    thread = threading.Thread(
        target=lambda: answers.append(log_in(identity, login="ada", password=password, now=NOW + 5)),
    )
    thread.start()
    return thread


def test_a_signed_in_request_is_admitted_while_somebody_elses_password_is_being_checked(tmp_path: Path) -> None:
    identity, hasher = _held(tmp_path, password="a guess")
    account(identity, "ada")
    account(identity, "grace")
    grace = log_in(identity, login="grace", password=PASSWORD, now=NOW)
    assert isinstance(grace, LoggedIn)
    answers: list[object] = []
    guessing = _logging_in(identity, "a guess", answers)
    assert hasher.began.wait(_WAIT)

    admitted: list[object] = []
    asking = threading.Thread(
        target=lambda: admitted.append(principal_of_session(identity, grace.session_id, now=NOW + 5)),
    )
    asking.start()
    asking.join(2.0)
    waited = asking.is_alive()
    hasher.let_go.set()
    guessing.join(_WAIT)
    asking.join(_WAIT)

    assert not waited, "the signed-in request waited for the check of somebody else's password"
    assert admitted and admitted[0] is not None
    assert isinstance(answers[0], LoginRefused)


def test_an_account_locked_while_its_password_was_checked_is_refused_the_right_password(tmp_path: Path) -> None:
    identity, hasher = _held(tmp_path, password=PASSWORD, periods=IdentityPeriods(login_failure_limit=3))
    account(identity, "ada")
    answers: list[object] = []
    right = _logging_in(identity, PASSWORD, answers)
    assert hasher.began.wait(_WAIT)
    for attempt in range(3):
        log_in(identity, login="ada", password="wrong", now=NOW + attempt)
    hasher.let_go.set()
    right.join(_WAIT)

    assert isinstance(answers[0], LoginRefused)
    assert answers[0].reason == "locked"


def test_a_password_replaced_or_an_account_disabled_during_the_check_is_not_logged_in(tmp_path: Path) -> None:
    for number, change in enumerate((
        lambda identity, made: set_password(identity, made.id, "another long passphrase 42"),
        lambda identity, made: disable_account(identity, made.id, now=NOW + 1),
    )):
        identity, hasher = _held(tmp_path / str(number), password=PASSWORD)
        made = account(identity, "ada")
        account(identity, "root", administrator=True)
        answers: list[object] = []
        right = _logging_in(identity, PASSWORD, answers)
        assert hasher.began.wait(_WAIT)
        change(identity, made)
        hasher.let_go.set()
        right.join(_WAIT)

        assert isinstance(answers[0], LoginRefused), "the account that was checked is not the account there is now"


def test_only_a_few_passwords_are_checked_at_once(tmp_path: Path) -> None:
    hasher = Argon2idHasher(at_once=2)
    stored = hasher.hash("a password of some length")
    running = peak = 0
    counting = threading.Lock()
    several = threading.Barrier(2, timeout=_WAIT)
    verify = hasher._argon2.verify  # noqa: SLF001 - the library call the adapter bounds

    def watched(stored_hash: str, password: str) -> bool:
        nonlocal running, peak
        with counting:
            running += 1
            peak = max(peak, running)
        try:
            several.wait()  # two do run together; a third would have to be inside with them to pass
        except threading.BrokenBarrierError:
            pass
        try:
            return bool(verify(stored_hash, password))
        finally:
            with counting:
                running -= 1

    hasher._argon2 = type("Watched", (), {"verify": staticmethod(watched)})()  # noqa: SLF001
    threads = [threading.Thread(target=hasher.verifies, args=(stored, "a password of some length")) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(_WAIT * 4)

    assert peak == 2
