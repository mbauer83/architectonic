"""The list of accounts, narrowed to those asked for and in the order asked for. [G10]

A deployment's accounts were listed whole, by id — an order that says nothing. Finding one account, the
disabled ones, those that come through the identity provider, or those about to end meant reading every
page.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.rest.routers._account_listing import ORDERS, AccountsAsked
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_ACCOUNTS = "/admin/api/access/accounts"


def _row(account_id: str, login: str | None, **more: Any) -> dict[str, Any]:
    return {
        "id": account_id, "login": login, "display_name": login.title() if login else None,
        "email": f"{login}@example.org" if login else None, "state": "active", "origin": "local",
        "expires_at": None, "created_at": 100, **more,
    }


_ROWS = [
    _row("usr_3", "Zed", created_at=300),
    _row("usr_1", "ada", created_at=200, expires_at=1_000),
    _row("usr_2", "ben", state="disabled", created_at=100, expires_at=5_000),
    _row("usr_4", None, state="purged", created_at=50),
    _row("usr_5", "cy", origin="provider", email="cyril@elsewhere.example", created_at=400),
]


def _ids(asked: AccountsAsked, order: str = "id") -> list[str]:
    return [row["id"] for row in sorted((row for row in _ROWS if asked.admits(row)), key=ORDERS[order])]


class TestWhichAccounts:
    def test_nothing_stated_is_every_account(self) -> None:
        assert _ids(AccountsAsked()) == ["usr_1", "usr_2", "usr_3", "usr_4", "usr_5"]

    def test_a_part_of_a_login_a_name_or_an_address_whatever_its_case(self) -> None:
        assert _ids(AccountsAsked(q="AD")) == ["usr_1"]
        assert _ids(AccountsAsked(q="elsewhere")) == ["usr_5"]
        assert _ids(AccountsAsked(q="example.org")) == ["usr_1", "usr_2", "usr_3"], "a purged account has none"

    def test_a_state_and_how_it_logs_in(self) -> None:
        assert _ids(AccountsAsked(state="disabled")) == ["usr_2"]
        assert _ids(AccountsAsked(sign_in="provider")) == ["usr_5"]
        assert _ids(AccountsAsked(state="active", sign_in="local")) == ["usr_1", "usr_3"]

    def test_those_that_end_by_a_time_and_not_those_that_never_end(self) -> None:
        assert _ids(AccountsAsked(ending_by=1_000)) == ["usr_1"]
        assert _ids(AccountsAsked(ending_by=9_000)) == ["usr_1", "usr_2"]


class TestTheOrder:
    def test_by_login_ignores_case_and_puts_the_purged_last(self) -> None:
        assert _ids(AccountsAsked(), "login") == ["usr_1", "usr_2", "usr_5", "usr_3", "usr_4"]

    def test_by_creation_is_oldest_first(self) -> None:
        assert _ids(AccountsAsked(), "created") == ["usr_4", "usr_2", "usr_1", "usr_3", "usr_5"]


@pytest.fixture
def served(tmp_path: Path) -> tuple[ServedAccounts, Any]:
    served = serving_accounts(tmp_path)
    account(served.identity, "olga", administrator=True, role=None)
    for login in ("zed", "ada", "ben"):
        account(served.identity, login)
    olga = served.client()
    assert served.log_in(olga, "olga").status_code == 200
    return served, olga


class TestTheRoute:
    def test_narrows_counts_what_was_asked_and_pages_inside_it(self, served: tuple[ServedAccounts, Any]) -> None:
        accounts, olga = served
        ben = next(row for row in olga.get(_ACCOUNTS).json()["items"] if row["login"] == "ben")
        disabled = olga.patch(f"{_ACCOUNTS}/{ben['id']}", json={"state": "disabled"}, headers=accounts.page_headers)
        assert disabled.status_code == 200, disabled.text

        active = olga.get(_ACCOUNTS, params={"state": "active", "sort": "login", "limit": 2}).json()
        rest = olga.get(
            _ACCOUNTS, params={"state": "active", "sort": "login", "limit": 2, "cursor": active["next_cursor"]},
        ).json()

        assert active["total"] == 3
        assert [row["login"] for row in (*active["items"], *rest["items"])] == ["ada", "olga", "zed"]
        assert [row["login"] for row in olga.get(_ACCOUNTS, params={"q": "BE"}).json()["items"]] == ["ben"]
        assert olga.get(_ACCOUNTS, params={"sign_in": "provider"}).json()["total"] == 0

    @pytest.mark.parametrize("asked", [{"state": "sleeping"}, {"sort": "password"}, {"ending_within_days": -1}])
    def test_refuses_what_is_not_a_way_to_narrow_or_order_it(
        self, served: tuple[ServedAccounts, Any], asked: dict[str, Any],
    ) -> None:
        _accounts, olga = served

        assert olga.get(_ACCOUNTS, params=asked).status_code == 422
