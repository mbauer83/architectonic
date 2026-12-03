"""The revocation journal, the purge of deactivated accounts, and restoring a backup
(acceptance 1.1, 1.8b, 1.8c; C5, SC04, SC05, SC25)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from src.application.identity.accounts import (
    create_account,
    demote_system_administrator,
    disable_account,
    enable_account,
    make_system_administrator,
    purge_deactivated,
)
from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.restoration import restore, store_behind_journal
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in, principal_of_session
from src.application.identity.system_administrators import system_administrators
from src.application.identity.tokens import mint_token, principal_of_token, revoke_token
from src.domain.identity.token_scope import TokenScope
from tests.support.identity_fixtures import NOW, PASSWORD, account, identity_in

_SCOPE = TokenScope(engagements=frozenset({"ENG-A"}))
_DAY = 86400


def _back_up(identity: Identity, root: Path) -> Path:
    """Copy the store's volume, as a backup job would. The journal's volume is not part of it."""
    with identity.store.writing():
        pass  # nothing in flight
    backup = root / "backup"
    shutil.copytree(root / "identity", backup)
    return backup


def _copy_back(identity: Identity, root: Path, backup: Path) -> Identity:
    """Put the backup where the store was, by hand, and open it."""
    identity.store.close()  # type: ignore[attr-defined]
    shutil.rmtree(root / "identity")
    shutil.copytree(backup, root / "identity")
    return identity_in(root, periods=identity.periods)


def _behind(identity: Identity) -> str | None:
    with identity.store.reading() as view:
        behind = store_behind_journal(view.meta(), identity.journal.entries())
    return behind.reason if behind else None


def test_a_store_in_step_with_its_journal_is_served(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)
    disable_account(identity, account(identity, "ada").id, now=NOW)
    mint_token(identity, owner.id, name="agent", scope=_SCOPE, now=NOW)

    assert _behind(identity) is None


def test_a_store_copied_back_by_hand_is_not_served(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "owner", administrator=True)
    ada = account(identity, "ada")
    backup = _back_up(identity, tmp_path)
    disable_account(identity, ada.id, now=NOW + 10)

    copied = _copy_back(identity, tmp_path, backup)

    assert "older than revocations already made" in (_behind(copied) or "")


@pytest.mark.verifies("REQ@1796315253.eyGgboa")
def test_restoring_refuses_every_credential_and_keeps_what_was_revoked(tmp_path: Path) -> None:
    """Back up; mint T2; revoke T1; disable X; restore: T1, T2 and every session are refused, X stays disabled."""
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)
    x = account(identity, "x")
    t1 = mint_token(identity, owner.id, name="t1", scope=_SCOPE, now=NOW)
    session_before = log_in(identity, login="owner", password=PASSWORD, now=NOW)
    assert isinstance(session_before, LoggedIn)
    backup = _back_up(identity, tmp_path)

    t2 = mint_token(identity, owner.id, name="t2", scope=_SCOPE, now=NOW + 1)
    revoke_token(identity, t1.record.id, on_behalf_of=owner.id, now=NOW + 2)
    disable_account(identity, x.id, now=NOW + 3)
    session_after = log_in(identity, login="owner", password=PASSWORD, now=NOW + 4)
    assert isinstance(session_after, LoggedIn)

    restored = _copy_back(identity, tmp_path, backup)
    # In the backup T1 is not revoked and X is active: without a replay both would work again.
    with restored.store.reading() as view:
        assert view.token(t1.record.id).revoked_at is None  # type: ignore[union-attr]
        assert view.account(x.id).state == "active"  # type: ignore[union-attr]
    restore(restored, by="operator", now=NOW + 100)

    assert _behind(restored) is None
    assert principal_of_token(restored, t1.text, source=None, now=NOW + 101) is None
    assert principal_of_token(restored, t2.text, source=None, now=NOW + 101) is None
    assert principal_of_session(restored, session_before.session_id, now=NOW + 101) is None
    assert principal_of_session(restored, session_after.session_id, now=NOW + 101) is None
    with restored.store.reading() as view:
        assert view.account(x.id).state == "disabled"  # type: ignore[union-attr]
        assert view.token(t1.record.id).revoked_at is not None  # type: ignore[union-attr]
    assert isinstance(log_in(restored, login="x", password=PASSWORD, now=NOW + 102), LoginRefused)
    assert isinstance(log_in(restored, login="owner", password=PASSWORD, now=NOW + 102), LoggedIn)


def test_a_token_that_was_never_revoked_also_ends_at_a_restore(tmp_path: Path) -> None:
    """[Q-C] The epoch is new, so a credential the backup holds as valid is refused all the same: a journal
    that came back with the backup could not have said otherwise."""
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)
    kept = mint_token(identity, owner.id, name="kept", scope=_SCOPE, now=NOW)
    backup = _back_up(identity, tmp_path)

    restored = _copy_back(identity, tmp_path, backup)
    assert principal_of_token(restored, kept.text, source=None, now=NOW + 1) is not None
    restore(restored, by="operator", now=NOW + 2)

    assert principal_of_token(restored, kept.text, source=None, now=NOW + 3) is None


def test_a_store_from_before_a_restore_is_not_served_afterwards(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "owner", administrator=True)
    backup = _back_up(identity, tmp_path)
    restore(identity, by="operator", now=NOW + 1)

    copied = _copy_back(identity, tmp_path, backup)

    assert "not the one the revocation journal was last written for" in (_behind(copied) or "")


def test_what_was_given_back_before_the_restore_stays_given_and_nothing_is_granted(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)
    ada, grace = account(identity, "ada"), account(identity, "grace")
    make_system_administrator(identity, ada.id, actor="test", now=NOW)
    backup = _back_up(identity, tmp_path)
    # Ada: disabled then enabled, demoted then made owner again. Grace: made owner only after the backup.
    disable_account(identity, ada.id, now=NOW + 1)
    enable_account(identity, ada.id, now=NOW + 2)
    demote_system_administrator(identity, ada.id, actor="test", now=NOW + 3)
    make_system_administrator(identity, ada.id, actor="test", now=NOW + 4)
    make_system_administrator(identity, grace.id, actor="test", now=NOW + 5)

    restored = _copy_back(identity, tmp_path, backup)
    restore(restored, by="operator", now=NOW + 10)

    with restored.store.reading() as view:
        assert view.account(ada.id).state == "active"  # type: ignore[union-attr]
        assert system_administrators(view, NOW + 11) == {owner.id, ada.id}, "the journal gives nothing the backup lacks"


def test_the_restore_is_shown_to_owners_and_journaled(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)

    restore(identity, by="operator", now=NOW + 1)

    with identity.store.reading() as view:
        assert [notice.kind for notice in view.notices_unseen_by(owner.id)] == ["restored"]
    assert identity.journal.entries()[-1].kind == "restored"


@pytest.mark.verifies("REQ@1796315253.7iFWyP9")
def test_a_deactivated_account_is_purged_after_the_period_and_its_journal_entries_remain(tmp_path: Path) -> None:
    identity = identity_in(tmp_path, periods=IdentityPeriods(deactivated_retention_days=90))
    account(identity, "owner", administrator=True)
    ada = account(identity, "ada")
    disable_account(identity, ada.id, now=NOW)

    assert purge_deactivated(identity, now=NOW + 90 * _DAY - 1) == ()
    assert purge_deactivated(identity, now=NOW + 90 * _DAY) == (ada.id,)

    with identity.store.reading() as view:
        purged = view.account(ada.id)
    assert purged is not None
    assert (purged.login, purged.display_name, purged.email, purged.password_hash) == (None, None, None, None)
    stored = (tmp_path / "identity" / "identity.sqlite3").read_bytes()
    assert b"ada@example.org" not in stored and b"Ada" not in stored
    assert any(
        entry.kind == "account-disabled" and entry.subject["account"] == ada.id
        for entry in identity.journal.entries()
    )


def test_a_new_account_never_receives_an_old_id_and_may_take_a_purged_name(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    account(identity, "owner", administrator=True)
    ada = account(identity, "ada")
    disable_account(identity, ada.id, now=NOW)
    purge_deactivated(identity, now=NOW + 91 * _DAY)

    successor = account(identity, "ada", now=NOW + 92 * _DAY)

    assert successor.id != ada.id
    with identity.store.reading() as view:
        assert {account.id for account in view.accounts()} >= {ada.id, successor.id}, "the old id stays taken"


def test_the_journal_holds_opaque_ids_only(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    owner = create_account(
        identity, login="grace.hopper", password=PASSWORD, display_name="Grace Hopper",
        email="grace@example.org", system_administrator=True, actor="test", now=NOW,
    )
    zoltan = account(identity, "zoltan")
    token = mint_token(identity, zoltan.id, name="zoltan's laptop", scope=_SCOPE, now=NOW)
    revoke_token(identity, token.record.id, on_behalf_of=zoltan.id, now=NOW + 1)
    disable_account(identity, zoltan.id, now=NOW + 2)
    purge_deactivated(identity, now=NOW + 91 * _DAY)
    demote_target = account(identity, "second", administrator=True)
    demote_system_administrator(identity, owner.id, actor="grace.hopper", now=NOW + 3)

    journal = (tmp_path / "journal" / "revocations.jsonl").read_text()

    # Names with letters no hexadecimal id can spell, so a hit is the name and not a coincidence.
    for personal in ("grace", "Grace", "Hopper", "zoltan", "Zoltan", "example.org", "laptop", "second"):
        assert personal not in journal, personal
    assert zoltan.id in journal and token.record.id in journal and demote_target.id in journal


def test_disable_purge_then_restore_an_older_backup_leaves_the_account_disabled_and_purged(tmp_path: Path) -> None:
    """Acceptance 1.8c: the journal outlives the identity record it revokes."""
    identity = identity_in(tmp_path)
    account(identity, "owner", administrator=True)
    ada = account(identity, "ada")
    backup = _back_up(identity, tmp_path)
    disable_account(identity, ada.id, now=NOW + 1)
    purge_deactivated(identity, now=NOW + 91 * _DAY)

    restored = _copy_back(identity, tmp_path, backup)
    with restored.store.reading() as view:
        assert view.account(ada.id).state == "active"  # type: ignore[union-attr]
    restore(restored, by="operator", now=NOW + 92 * _DAY)

    with restored.store.reading() as view:
        after = view.account(ada.id)
    assert after is not None and after.state == "purged" and after.login is None and after.email is None
    assert isinstance(log_in(restored, login="ada", password=PASSWORD, now=NOW + 92 * _DAY + 1), LoginRefused)
