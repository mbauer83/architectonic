"""What a change of identity would change in everyone's access, worked out without making it. [G12]

The preview runs the very use case that would make the change, in a transaction that is rolled back.
So these hold it to both halves of that: it says what the change would do, and afterwards nothing has
been done — not in the store, not in the revocation journal, not to a session.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER, WRITER
from src.application.access.grants import Grant, current_grants
from src.application.access.identity_change_preview import IdentityChangePreview, preview_of
from src.application.identity.accounts import disable_account
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.roles import assign_role, remove_role
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import PrincipalId
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ON_THE_ENGAGEMENT = GrantScope(ENGAGEMENT)


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _previewed(served: ServedAccounts, make: Any, named: str = "a change") -> IdentityChangePreview:
    return preview_of(
        served.identity, make, named=named, engine=served.access.authorizer, cells=served.access.grid(), now=NOW,
    )


def _state(served: ServedAccounts) -> tuple[Any, ...]:
    """Everything a change that was made would have moved."""
    with served.identity.store.reading() as view:
        return (
            view.meta().generation, current_grants(view, NOW), tuple(account.state for account in view.accounts()),
            len(served.identity.journal.entries()),
        )


def _of(changes: Any, who: str) -> set[tuple[str, str]]:
    return {(change.cell.kind, change.action) for change in changes if change.subject == who}


def test_taking_a_role_away_shows_what_its_holder_would_lose_and_takes_nothing(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=READER)
    before = _state(served)
    the_role = Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT)

    shown = _previewed(served, lambda identity: remove_role(identity, the_role, actor="t", now=NOW))

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("entity", "read") in _of(shown.lost, ada.id)
    assert not shown.gained and not _of(shown.lost, ben.id), "nobody else is touched"
    assert _state(served) == before


def test_giving_a_role_shows_what_would_be_gained(served: ServedAccounts) -> None:
    ben = account(served.identity, "ben", role=READER)
    before = _state(served)
    wider = Grant("account", ben.id, WRITER, _ON_THE_ENGAGEMENT)

    shown = _previewed(served, lambda identity: assign_role(identity, wider, actor="t", now=NOW))

    assert ("entity", "write") in _of(shown.gained, ben.id) and not shown.lost
    assert ("entity", "read") not in _of(shown.gained, ben.id), "what was held already is not gained"
    assert _state(served) == before


def test_disabling_an_account_shows_everything_lost_and_ends_nothing(served: ServedAccounts) -> None:
    """Disabling ends sessions, revokes tokens and writes the revocation journal. None of it happens."""
    ada = account(served.identity, "ada", role=WRITER)
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200
    before = _state(served)

    shown = _previewed(served, lambda identity: disable_account(identity, ada.id, now=NOW))

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("diagram", "read") in _of(shown.lost, ada.id)
    assert _state(served) == before, "the store and the journal are as they were"
    assert browser.get("/api/access/me").json()["authenticated"], "and her session is still good"


def test_a_change_made_of_several_is_previewed_as_one(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=None)
    before = _state(served)

    def both(identity: Identity) -> None:
        remove_role(identity, Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)
        assign_role(identity, Grant("account", ben.id, READER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)

    shown = _previewed(served, both)

    assert ("entity", "write") in _of(shown.lost, ada.id) and ("entity", "read") in _of(shown.gained, ben.id)
    assert _state(served) == before


def test_a_change_that_would_be_refused_is_refused_and_changes_nothing(served: ServedAccounts) -> None:
    before = _state(served)

    with pytest.raises(IdentityRefused):
        _previewed(served, lambda identity: disable_account(identity, PrincipalId("usr_nobody"), now=NOW))

    assert _state(served) == before


def test_the_digest_names_this_outcome_of_this_change(served: ServedAccounts) -> None:
    ada = account(served.identity, "ada", role=WRITER)
    the_role = Grant("account", ada.id, WRITER, _ON_THE_ENGAGEMENT)

    def take(identity: Identity) -> object:
        return remove_role(identity, the_role, actor="t", now=NOW)

    first, again = _previewed(served, take, "take writer from ada"), _previewed(served, take, "take writer from ada")
    as_another_change = _previewed(served, take, "disable ada")
    assign_role(served.identity, Grant("account", ada.id, READER, _ON_THE_ENGAGEMENT), actor="t", now=NOW)
    once_she_also_reads = _previewed(served, take, "take writer from ada")

    assert first.digest == again.digest, "asked twice of the same state, it is the same"
    assert as_another_change.digest != first.digest, "another change that moves the same access is another"
    assert once_she_also_reads.digest != first.digest, "and so is the same change once it would do less"
