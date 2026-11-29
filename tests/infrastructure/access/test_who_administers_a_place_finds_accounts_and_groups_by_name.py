"""What the accounts and groups are called, read by whoever administers a place. [G14]

An engagement's administrator gives its roles to accounts and groups and has to find them; the list of
accounts says far more than a name and stays the system administrators'. So the names — id, login and
display name — are a list of their own, readable by anyone who administers the place addressed, and
narrowed by part of a login or a name, never of an address. The list of groups takes the same `q`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER
from src.application.identity.accounts import create_group, purge
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_NAMES = "/admin/api/access/account-names"
_ACCOUNTS = "/admin/api/access/accounts"
_GROUPS = "/admin/api/access/groups"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path)
    account(served.identity, "olga", administrator=True, role=None)
    account(served.identity, "erin", role=ADMIN)
    account(served.identity, "ada")
    account(served.identity, "ben", role=READER)
    return served


def _as(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _items(answer: Any) -> list[dict[str, Any]]:
    assert answer.status_code == 200, answer.text
    return list(answer.json()["items"])


def test_an_engagements_administrator_reads_the_names_and_not_the_accounts(served: ServedAccounts) -> None:
    erin = _as(served, "erin")

    names = _items(erin.get(_NAMES))

    assert [row["login"] for row in names] == sorted(row["login"] for row in names)
    assert {"ada", "ben", "erin", "olga"} <= {row["login"] for row in names}
    assert all(set(row) == {"id", "login", "display_name"} for row in names), "a name and nothing else"
    assert erin.get(_ACCOUNTS).status_code == 403, "the full list stays the system administrators'"


def test_a_system_administrator_reads_them_and_nobody_who_administers_nothing(served: ServedAccounts) -> None:
    assert _items(_as(served, "olga").get(_NAMES))
    assert _as(served, "ada").get(_NAMES).status_code == 403
    assert _as(served, "ben").get(_NAMES).status_code == 403


def test_they_are_narrowed_by_a_login_or_a_name_and_never_an_address(served: ServedAccounts) -> None:
    erin = _as(served, "erin")

    by_login = _items(erin.get(_NAMES, params={"q": "AD"}))
    by_name = _items(erin.get(_NAMES, params={"q": "Ben"}))
    by_address = _items(erin.get(_NAMES, params={"q": "@example.org"}))

    assert [row["login"] for row in by_login] == ["ada"]
    assert [row["login"] for row in by_name] == ["ben"]
    assert by_address == []


def test_a_purged_account_has_no_name_to_list(served: ServedAccounts) -> None:
    gone = account(served.identity, "gone")
    with served.identity.store.writing() as change:
        purge(change, gone)

    assert gone.id not in {row["id"] for row in _items(_as(served, "olga").get(_NAMES))}


def test_the_groups_are_narrowed_by_part_of_their_name(served: ServedAccounts) -> None:
    for name in ("Reviewers", "Modellers", "Review board"):
        create_group(served.identity, name=name, scope="engagement", engagement=ENGAGEMENT)

    found = _as(served, "erin").get(_GROUPS, params={"q": "review"})

    assert sorted(group["name"] for group in _items(found)) == ["Review board", "Reviewers"]
    assert found.json()["total"] == 2
