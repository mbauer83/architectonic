"""The last system administrator cannot be removed, disabled or demoted (acceptance 1.8a, SC06)."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from src.application.identity.accounts import (
    add_member,
    create_group,
    demote_system_administrator,
    disable_account,
    make_system_administrator,
    remove_member,
)
from src.application.identity.context import IdentityRefused
from src.application.identity.records import DEPLOYMENT, SYSTEM_ADMINISTRATOR, RoleAssignment
from src.application.identity.system_administrators import system_administrators
from tests.support.identity_fixtures import NOW, account, identity_in


def _owners(identity, now: int = NOW) -> frozenset[str]:  # type: ignore[no-untyped-def]
    with identity.store.reading() as view:
        return frozenset(system_administrators(view, now))


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
def test_the_last_owner_cannot_be_demoted(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)

    with pytest.raises(IdentityRefused) as refusal:
        demote_system_administrator(identity, owner.id, actor="test", now=NOW)

    assert refusal.value.code == "last_system_administrator"
    assert _owners(identity) == {owner.id}


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
def test_the_last_owner_cannot_be_disabled_and_keeps_what_it_held(tmp_path: Path) -> None:
    from src.application.identity.sessions import log_in, principal_of_session
    from tests.support.identity_fixtures import PASSWORD

    identity = identity_in(tmp_path)
    owner = account(identity, "owner", administrator=True)
    session_id = log_in(identity, login="owner", password=PASSWORD, now=NOW).session_id  # type: ignore[union-attr]

    with pytest.raises(IdentityRefused):
        disable_account(identity, owner.id, now=NOW + 1)

    assert principal_of_session(identity, session_id, now=NOW + 2) is not None, "the refused change undid itself"
    assert identity.journal.entries()[-1].kind == "assignment-added", "nothing was journaled for a change not made"


def test_one_of_two_owners_can_go(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    first, second = account(identity, "first", administrator=True), account(identity, "second", administrator=True)

    demote_system_administrator(identity, first.id, actor="test", now=NOW)

    assert _owners(identity) == {second.id}


def test_two_concurrent_demotions_of_the_last_two_owners_leave_one(tmp_path: Path) -> None:
    """Each demotion alone is allowed. Checked outside the write, both would pass; inside it, one is refused."""
    for attempt in range(8):
        directory = tmp_path / str(attempt)
        identity = identity_in(directory)
        first, second = account(identity, "first", administrator=True), account(identity, "second", administrator=True)
        # A second connection to the same file, as the recovery command or another worker would hold.
        other = identity_in(directory)
        start = threading.Barrier(2)
        refusals: list[str] = []

        def demote(through, principal_id) -> None:  # type: ignore[no-untyped-def]
            start.wait()
            try:
                demote_system_administrator(through, principal_id, actor="test", now=NOW)
            except IdentityRefused as refused:
                refusals.append(refused.code)

        threads = [
            threading.Thread(target=demote, args=(identity, first.id)),
            threading.Thread(target=demote, args=(other, second.id)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert refusals == ["last_system_administrator"], attempt
        assert len(_owners(identity)) == 1, attempt


def test_an_owner_through_a_group_counts_and_removing_the_membership_is_guarded(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    owners = create_group(identity, name="owners", scope="deployment")
    with identity.store.writing() as change:
        held = RoleAssignment("group", owners.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT)
        change.put_assignment(held, actor="test", at=NOW)
    add_member(identity, owners.id, ada.id, now=NOW)
    assert _owners(identity) == {ada.id}

    with pytest.raises(IdentityRefused) as refusal:
        remove_member(identity, owners.id, ada.id, now=NOW)

    assert refusal.value.code == "last_system_administrator"
    assert _owners(identity) == {ada.id}


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
def test_an_expired_assignment_or_membership_no_longer_makes_an_owner(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada, grace = account(identity, "ada"), account(identity, "grace")
    owners = create_group(identity, name="owners", scope="deployment")
    with identity.store.writing() as change:
        held = RoleAssignment("group", owners.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT)
        change.put_assignment(held, actor="test", at=NOW)
        change.put_assignment(
            RoleAssignment("account", grace.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT, expires_at=NOW + 50),
            actor="test", at=NOW,
        )
    add_member(identity, owners.id, ada.id, expires_at=NOW + 100, now=NOW)

    assert _owners(identity, NOW + 49) == {ada.id, grace.id}
    assert _owners(identity, NOW + 50) == {ada.id}
    assert _owners(identity, NOW + 100) == frozenset()


def test_a_deployment_with_no_owner_yet_can_be_given_its_first(tmp_path: Path) -> None:
    identity = identity_in(tmp_path)
    ada = account(identity, "ada")
    disable_account(identity, account(identity, "grace").id, now=NOW)

    make_system_administrator(identity, ada.id, actor="test", now=NOW)

    assert _owners(identity) == {ada.id}
