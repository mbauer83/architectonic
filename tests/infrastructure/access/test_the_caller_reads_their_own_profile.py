"""The caller's own account, as its holder is shown it: the address, where the account comes from, when it
ends, and the groups it is in — marked where the identity provider put it there. [SS.2, SS.3]

An account of the identity provider is told so, with the provider's issuer and the name the deployment
gives it: its page shows its fields read-only and says where its password is kept.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.records import Group, Membership
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.identity_provider import ISSUER, TestProvider

_ME = "/api/access/me"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path, provider=TestProvider(), oidc_label="Company login")


def _as(served: ServedAccounts, login: str, **made: Any) -> tuple[Any, str]:
    made_account = account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made_account.id


def _join(served: ServedAccounts, account_id: str, *memberships: tuple[str, str, str, int | None]) -> None:
    with served.identity.store.writing() as change:
        for group_id, name, source, ends in memberships:
            if change.group(group_id) is None:
                change.insert_group(Group(group_id, name, "deployment"))
            change.put_membership(Membership(group_id, account_id, ends, source))  # type: ignore[arg-type]


def _profile(browser: Any) -> dict[str, Any]:
    answer = browser.get(_ME)
    assert answer.status_code == 200, answer.text
    return answer.json()["principal"]["profile"]


class TestALocalAccount:
    def test_reads_its_address_origin_end_and_groups(self, served: ServedAccounts) -> None:
        ada, ada_id = _as(served, "ada")
        _join(
            served, ada_id,
            ("grp_b", "reviewers", "local", NOW + 3_600_000),
            ("grp_a", "Architects", "provider", None),
            ("grp_c", "former", "local", 1_000_000_000),
        )
        with served.identity.store.writing() as change:
            held = change.account(ada_id)  # type: ignore[arg-type]
            assert held is not None
            change.replace_account(replace(held, expires_at=NOW + 86_400_000))

        profile = _profile(ada)

        assert profile == {
            "email": "ada@example.org", "origin": "local", "provider": None, "provider_label": None,
            "expires_at": NOW + 86_400_000,
            "groups": [
                {"id": "grp_a", "name": "Architects", "source": "provider", "expires_at": None},
                {"id": "grp_b", "name": "reviewers", "source": "local", "expires_at": NOW + 3_600_000},
            ],
        }, "an ended membership is not listed; the rest are by name, each saying who put the account there"

    def test_lists_only_the_callers_own_groups(self, served: ServedAccounts) -> None:
        ada, _ = _as(served, "ada")
        _bob, bob_id = _as(served, "bob")
        _join(served, bob_id, ("grp_x", "bobs-team", "local", None))

        assert _profile(ada)["groups"] == []


class TestAnAccountOfTheIdentityProvider:
    def test_is_told_which_provider_and_what_the_deployment_calls_it(self, served: ServedAccounts) -> None:
        sam, sam_id = _as(served, "sam")
        with served.identity.store.writing() as change:
            change.link_external(ISSUER, "subject-of-sam", sam_id, NOW)  # type: ignore[arg-type]

        profile = _profile(sam)

        assert (profile["origin"], profile["provider"], profile["provider_label"]) == (
            "provider", ISSUER, "Company login",
        )

    def test_of_a_provider_no_longer_configured_has_no_label(self, served: ServedAccounts) -> None:
        sam, sam_id = _as(served, "sam")
        with served.identity.store.writing() as change:
            change.link_external("https://old-idp.example", "subject-of-sam", sam_id, NOW)  # type: ignore[arg-type]

        profile = _profile(sam)

        assert (profile["origin"], profile["provider"], profile["provider_label"]) == (
            "provider", "https://old-idp.example", None,
        )
