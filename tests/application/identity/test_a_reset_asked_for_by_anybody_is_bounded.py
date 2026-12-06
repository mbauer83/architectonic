"""A reset anybody can ask for by typing an address leaves an administrator's link alone, and is sent seldom.
[E13]

Issuing a link drops the account's earlier unused one, so an anonymous request five minutes after an
administrator issued a link ended that link and sent a second mail; and it could do so every five minutes.
Now a request does nothing while an administrator's link is usable, and at most a few reset mails a day reach
one account.
"""

from __future__ import annotations

from pathlib import Path

from src.application.identity.password_links import (
    RESET_REQUESTS_PER_DAY,
    greeting_of,
    issue_link,
    request_reset,
)
from tests.support.identity_fixtures import NOW, account, identity_in

_DAY = 86400
_APART = 3600


def test_an_administrators_link_outlives_a_request_for_a_reset(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    issued = issue_link(identity, ada.id, kind="reset", by="usr_admin", now=NOW)

    requested = request_reset(identity, "ada", now=NOW + 600)

    assert requested is None
    assert greeting_of(identity, issued.secret, now=NOW + 601) is not None


def test_once_the_administrators_link_has_expired_a_reset_is_sent(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    issue_link(identity, ada.id, kind="reset", by="usr_admin", now=NOW)

    assert request_reset(identity, "ada", now=NOW + _DAY) is not None


def test_a_holders_reset_still_replaces_their_own_earlier_one(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")
    first = request_reset(identity, "ada", now=NOW)
    second = request_reset(identity, "ada", now=NOW + _APART)

    assert first is not None and second is not None
    assert greeting_of(identity, first.issued.secret, now=NOW + _APART + 1) is None
    assert greeting_of(identity, second.issued.secret, now=NOW + _APART + 1) is not None


def test_an_account_is_sent_a_few_resets_a_day_and_no_more(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")

    sent = [request_reset(identity, "ada", now=NOW + number * _APART) for number in range(RESET_REQUESTS_PER_DAY + 1)]

    assert all(requested is not None for requested in sent[:RESET_REQUESTS_PER_DAY])
    assert sent[RESET_REQUESTS_PER_DAY] is None
    assert request_reset(identity, "ada", now=NOW + _DAY + _APART) is not None, "a day later it is sent again"
