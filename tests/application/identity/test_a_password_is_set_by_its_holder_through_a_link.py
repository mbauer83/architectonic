"""Password links (I-23): the holder of an account sets its password; nobody sets it for them.

A link is single-use, short-lived, the only usable one of its account, and stored only as a keyed hash.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from src.application.identity.accounts import create_account, disable_account
from src.application.identity.context import IdentityPeriods, IdentityRefused
from src.application.identity.password_links import SECRET_PREFIX, greeting_of, issue_link, redeem_link
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in, principal_of_session
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.identity.token_scope import TokenScope
from tests.support.identity_fixtures import ENGAGEMENT, NOW, PASSWORD, account, identity_in

NEW_PASSWORD = "nine amber lanterns over the weir"
_HOUR = 3600


def _refused_with(code: str) -> pytest.RaisesExc[IdentityRefused]:
    return pytest.raises(IdentityRefused, check=lambda refused: refused.code == code)


def test_an_invited_account_sets_its_first_password_and_can_then_log_in(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = create_account(identity, login="ada", password=None, actor="test", now=NOW)
    issued = issue_link(identity, ada.id, kind="invite", by="admin", now=NOW)

    assert issued.secret.startswith(SECRET_PREFIX)
    greeting = greeting_of(identity, issued.secret, now=NOW + 1)
    assert greeting is not None and (greeting.kind, greeting.login) == ("invite", "ada")
    assert redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 2) == ada.id
    assert isinstance(log_in(identity, login="ada", password=NEW_PASSWORD, now=NOW + 3), LoggedIn)


def test_a_link_works_once(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    issued = issue_link(identity, ada.id, kind="reset", by="self", now=NOW)
    redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 1)

    assert greeting_of(identity, issued.secret, now=NOW + 2) is None
    with _refused_with("link_unusable"):
        redeem_link(identity, issued.secret, password="twelve quiet barges at noon", now=NOW + 2)
    assert isinstance(log_in(identity, login="ada", password=NEW_PASSWORD, now=NOW + 3), LoggedIn)


def test_an_invitation_lasts_three_days_and_a_reset_one_hour(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada, bo = account(identity, "ada"), account(identity, "bo")
    invite = issue_link(identity, ada.id, kind="invite", by="admin", now=NOW)
    reset = issue_link(identity, bo.id, kind="reset", by="self", now=NOW)

    assert invite.link.expires_at == NOW + 72 * _HOUR and reset.link.expires_at == NOW + _HOUR
    assert greeting_of(identity, invite.secret, now=NOW + 72 * _HOUR - 1) is not None
    assert greeting_of(identity, reset.secret, now=NOW + _HOUR - 1) is not None
    for issued, at in ((invite, NOW + 72 * _HOUR), (reset, NOW + _HOUR)):
        assert greeting_of(identity, issued.secret, now=at) is None
        with _refused_with("link_unusable"):
            redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=at)
    assert isinstance(log_in(identity, login="bo", password=PASSWORD, now=NOW + 2 * _HOUR), LoggedIn)


def test_the_periods_are_the_deployments_to_set(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=IdentityPeriods(invite_seconds=600, reset_seconds=60))
    ada = account(identity, "ada")

    assert issue_link(identity, ada.id, kind="invite", by="admin", now=NOW).link.expires_at == NOW + 600
    assert issue_link(identity, ada.id, kind="reset", by="admin", now=NOW).link.expires_at == NOW + 60


def test_a_new_link_replaces_the_one_before_it(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    first = issue_link(identity, ada.id, kind="reset", by="self", now=NOW)
    second = issue_link(identity, ada.id, kind="reset", by="self", now=NOW + 5)

    with _refused_with("link_unusable"):
        redeem_link(identity, first.secret, password=NEW_PASSWORD, now=NOW + 6)
    assert redeem_link(identity, second.secret, password=NEW_PASSWORD, now=NOW + 6) == ada.id


def test_redeeming_ends_every_session_and_token_of_the_account(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    session = log_in(identity, login="ada", password=PASSWORD, now=NOW)
    assert isinstance(session, LoggedIn)
    token = mint_token(identity, ada.id, name="ci", scope=TokenScope(frozenset({ENGAGEMENT})), now=NOW)
    issued = issue_link(identity, ada.id, kind="reset", by="self", now=NOW + 1)

    # Asking for a link ends nothing: a stranger who types a login name locks nobody out.
    assert principal_of_session(identity, session.session_id, now=NOW + 2) is not None
    assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW + 2), LoggedIn)

    redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 3)

    assert principal_of_session(identity, session.session_id, now=NOW + 4) is None
    assert principal_of_token(identity, token.text, source=None, now=NOW + 4) is None
    assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW + 4), LoginRefused)


def test_a_reset_that_signs_out_ends_the_old_password_at_once(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    session = log_in(identity, login="ada", password=PASSWORD, now=NOW)
    assert isinstance(session, LoggedIn)

    issued = issue_link(identity, ada.id, kind="reset", by="admin", now=NOW + 1, sign_out=True)

    assert principal_of_session(identity, session.session_id, now=NOW + 2) is None
    assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW + 2), LoginRefused)
    redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 3)
    assert isinstance(log_in(identity, login="ada", password=NEW_PASSWORD, now=NOW + 4), LoggedIn)


def test_a_password_that_is_refused_leaves_the_link_usable(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    issued = issue_link(identity, ada.id, kind="reset", by="self", now=NOW)

    with _refused_with("password_unacceptable"):
        redeem_link(identity, issued.secret, password="short", now=NOW + 1)

    assert redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 2) == ada.id


def test_a_disabled_account_gets_no_link_and_cannot_use_one_it_had(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "root", administrator=True)
    ada = account(identity, "ada")
    issued = issue_link(identity, ada.id, kind="reset", by="self", now=NOW)
    disable_account(identity, ada.id, now=NOW + 1)

    assert greeting_of(identity, issued.secret, now=NOW + 2) is None
    with _refused_with("link_unusable"):
        redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 2)
    with _refused_with("unknown_account"):
        issue_link(identity, ada.id, kind="reset", by="admin", now=NOW + 2)


@pytest.mark.parametrize("secret", ["", "arch_pwl_", "arch_pwl_" + "A" * 43, "not a link at all"])
def test_a_secret_nobody_issued_is_refused_like_a_used_one(tmp_path: Path, secret: str) -> None:
    identity = identity_in(tmp_path)
    account(identity, "ada")

    assert greeting_of(identity, secret, now=NOW) is None
    with _refused_with("link_unusable"):
        redeem_link(identity, secret, password=NEW_PASSWORD, now=NOW)


def test_the_store_holds_no_secret_and_a_copy_under_another_pepper_redeems_nothing(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    issued = issue_link(identity, ada.id, kind="reset", by="self", now=NOW)

    database = tmp_path / "identity" / "identity.sqlite3"
    with sqlite3.connect(database) as connection:
        rows = connection.execute("SELECT * FROM password_links").fetchall()
    assert len(rows) == 1
    assert issued.secret not in repr(rows) and issued.secret.removeprefix(SECRET_PREFIX) not in repr(rows)
    assert issued.secret.encode() not in database.read_bytes()

    elsewhere = replace(identity, pepper=b"another pepper")
    assert greeting_of(elsewhere, issued.secret, now=NOW + 1) is None
    with _refused_with("link_unusable"):
        redeem_link(elsewhere, issued.secret, password=NEW_PASSWORD, now=NOW + 1)


def test_there_are_no_links_where_passwords_are_for_break_glass_accounts_only(tmp_path: Path) -> None:
    open_identity = identity_in(tmp_path)
    ada = account(open_identity, "ada")
    issued = issue_link(open_identity, ada.id, kind="reset", by="self", now=NOW)
    identity = replace(open_identity, password_logins=frozenset({"ada"}))

    assert greeting_of(identity, issued.secret, now=NOW + 1) is None
    with _refused_with("password_links_off"):
        redeem_link(identity, issued.secret, password=NEW_PASSWORD, now=NOW + 1)
    with _refused_with("password_links_off"):
        issue_link(identity, ada.id, kind="reset", by="admin", now=NOW + 1)
