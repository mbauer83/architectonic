"""The store file, the journal file and the real password hasher."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from src.infrastructure.identity.argon2_hasher import Argon2idHasher
from src.infrastructure.identity.jsonl_journal import JournalUnreadable, JsonlRevocationJournal
from src.infrastructure.identity.sqlite_store import SqliteIdentityStore
from tests.support.identity_fixtures import NOW, account, identity_in


def test_the_store_file_is_readable_by_its_owner_only(tmp_path: Path) -> None:
    store = SqliteIdentityStore(tmp_path / "identity" / "identity.sqlite3")

    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(store.path.parent.stat().st_mode) == 0o700


def test_each_store_instance_has_its_own_epoch_and_keeps_it(tmp_path: Path) -> None:
    first = SqliteIdentityStore(tmp_path / "a" / "identity.sqlite3")
    second = SqliteIdentityStore(tmp_path / "b" / "identity.sqlite3")
    with first.reading() as view:
        epoch = view.meta().epoch
    first.close()

    with SqliteIdentityStore(tmp_path / "a" / "identity.sqlite3").reading() as view, second.reading() as other:
        assert view.meta().epoch == epoch
        assert other.meta().epoch != epoch


def test_the_generation_rises_with_authority_and_not_with_bookkeeping(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)

    def generation() -> int:
        with identity.store.reading() as view:
            return view.meta().generation

    start = generation()
    ada = account(identity, "ada", role=None)
    after_account = generation()
    with identity.store.writing() as change:
        change.record_login_failure(ada.id, "192.0.2.10", NOW, lapsing_after=900)
        change.add_notice(at=NOW, kind="note", detail="x")
    after_bookkeeping = generation()

    assert after_account == start + 1
    assert after_bookkeeping == after_account


def test_a_failed_write_changes_nothing(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")

    with pytest.raises(RuntimeError), identity.store.writing() as change:
        change.delete_sessions_of(ada.id)
        change.add_notice(at=NOW, kind="note", detail="x")
        raise RuntimeError("stop")

    with identity.store.reading() as view:
        assert view.notices_unseen_by(ada.id) == ()


def test_journal_entries_are_numbered_and_read_back_as_written(tmp_path: Path) -> None:
    journal = JsonlRevocationJournal(tmp_path / "journal")

    first = journal.append(at=NOW, kind="token-revoked", subject={"token": "tok_1"}, generation=4, epoch="e1")
    second = journal.append(at=NOW + 1, kind="account-disabled", subject={"account": "usr_1"}, generation=5, epoch="e1")

    assert (first.sequence, second.sequence) == (1, 2)
    assert JsonlRevocationJournal(tmp_path / "journal").entries() == (first, second)
    assert stat.S_IMODE(journal.path.stat().st_mode) == 0o600


def test_a_damaged_journal_line_stops_the_reader(tmp_path: Path) -> None:
    journal = JsonlRevocationJournal(tmp_path / "journal")
    journal.append(at=NOW, kind="token-revoked", subject={"token": "tok_1"}, generation=4, epoch="e1")
    with journal.path.open("a") as damaged:
        damaged.write('{"sequence": 2, "kind": "account-disabled"\n')

    with pytest.raises(JournalUnreadable, match="line 2"):
        journal.entries()


def test_old_entries_are_dropped_and_the_newest_is_always_kept(tmp_path: Path) -> None:
    journal = JsonlRevocationJournal(tmp_path / "journal")
    for offset in range(4):
        journal.append(
            at=NOW + offset, kind="token-revoked", subject={"token": f"t{offset}"}, generation=offset, epoch="e",
        )

    assert journal.drop_before(NOW + 2) == 2
    assert [entry.at for entry in journal.entries()] == [NOW + 2, NOW + 3]
    assert journal.drop_before(NOW + 100) == 1
    assert [entry.at for entry in journal.entries()] == [NOW + 3]


def test_argon2id_verifies_its_own_hash_and_nothing_else() -> None:
    hasher = Argon2idHasher()

    stored = hasher.hash("seven grey herons at dawn")

    assert stored.startswith("$argon2id$")
    assert hasher.verifies(stored, "seven grey herons at dawn")
    assert not hasher.verifies(stored, "seven grey herons at dusk")
    assert not hasher.verifies("not a hash", "seven grey herons at dawn")
    assert not hasher.needs_rehash(stored)
    hasher.spend_a_verification()
