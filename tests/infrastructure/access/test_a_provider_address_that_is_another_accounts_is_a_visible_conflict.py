"""A provider sign-in that gives a linked account an address another account has keeps the old address
and signs in — and the conflict is visible: on the account's reads with both addresses, in the change
history, and as mail held to the account. It clears when the addresses no longer collide.
[owner 2026-12-01 (Q1)]"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.address_conflicts import mail_is_held
from src.application.identity.password_links import IssuedLink
from src.application.identity.profile import change_profile
from src.application.identity.records import PasswordLink
from src.application.identity.single_sign_on import GroupMapping, ProviderIdentity, sign_in
from src.application.mail import Delivery, Message
from src.infrastructure.rest.routers.access_password_links import _mailed
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ISSUER = "https://login.example.org/realms/main"


@dataclass
class _Outbox:
    sends: bool = True
    sent: list[str] = field(default_factory=list)

    def send(self, to: str, message: Message) -> Delivery:
        self.sent.append(to)
        return Delivery(True)


@pytest.fixture
def outbox() -> _Outbox:
    return _Outbox()


@pytest.fixture
def served(tmp_path: Path, outbox: _Outbox) -> ServedAccounts:
    return serving_accounts(tmp_path, mailer=outbox)


def _sam(served: ServedAccounts, email: str, at: int = NOW) -> str:
    who = ProviderIdentity(_ISSUER, "sub-sam", username="sam", email=email)
    return str(sign_in(served.identity, who, GroupMapping({}), now=at).principal.id)


def _olga(served: ServedAccounts) -> Any:
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _row(olga: Any, account_id: str) -> dict[str, Any]:
    rows = {row["id"]: row for row in olga.get("/admin/api/access/accounts").json()["items"]}
    return rows[account_id]


def test_the_account_keeps_its_address_and_shows_both(served: ServedAccounts) -> None:
    olga = _olga(served)
    account(served.identity, "ada")
    sam = _sam(served, "sam@example.org")

    again = _sam(served, "ada@example.org", NOW + 60)

    assert again == sam, "the sign-in is not refused"
    row = _row(olga, sam)
    assert row["email"] == "sam@example.org"
    assert row["address_conflict"] == {"kept": "sam@example.org", "provider": "ada@example.org", "since": NOW + 60}
    kinds = [(change["kind"], change["by"]) for change in olga.get("/admin/api/access/changes").json()["items"]]
    assert ("address-conflict-opened", sam) in kinds


def test_mail_to_the_account_is_held_while_it_is_open(served: ServedAccounts, outbox: _Outbox) -> None:
    account(served.identity, "ada")
    sam = _sam(served, "sam@example.org")
    _sam(served, "ada@example.org", NOW + 60)
    link = PasswordLink("pwl_x", sam, "reset", NOW, NOW + 3600, "test")  # type: ignore[arg-type]

    delivered, reason = _mailed(served.access, IssuedLink(link, "arch_pwl_x"), to="sam@example.org", login="sam",
                                display_name=None)

    assert (delivered, outbox.sent) == (False, []) and reason is not None and "held" in reason
    with served.identity.store.reading() as view:
        assert mail_is_held(view, sam)  # type: ignore[arg-type]


def test_it_clears_when_the_addresses_no_longer_collide(served: ServedAccounts) -> None:
    olga = _olga(served)
    ada = account(served.identity, "ada")
    sam = _sam(served, "sam@example.org")
    _sam(served, "ada@example.org", NOW + 60)

    change_profile(served.identity, ada.id, email="ada.new@example.org")

    assert _row(olga, sam)["address_conflict"] is None, "over on reading at once"
    _sam(served, "ada@example.org", NOW + 120)
    assert (_row(olga, sam)["email"], _row(olga, sam)["address_conflict"]) == ("ada@example.org", None)
    kinds = [change["kind"] for change in olga.get("/admin/api/access/changes").json()["items"]]
    assert "address-conflict-cleared" in kinds
