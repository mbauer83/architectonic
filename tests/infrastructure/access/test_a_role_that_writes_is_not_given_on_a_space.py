"""A role that lets its holder change content is given on an engagement, not on a space — for now. [4.6, I-20]

Reads are confined to a space end to end. A write is confined only where its effects are judged before
they are published, which does not yet hold for every write, so a role that writes on a space would be a
role that says "you may" to someone for whom nothing then works. Until the write stage lands the
assignment itself is refused, by asking the policy set in force what the role would let its holder do —
so a role the deployment defined is judged exactly as a shipped one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import Grant
from src.application.identity.spaces import create_space
from src.domain.identity.grant_scope import GrantScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_ROLES_OF_THE_DEPLOYMENT = '''
@id("role-reviewer")
permit(principal in ?principal, action in Action::"read", resource in ?resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };

@id("role-drafter")
permit(principal in ?principal, action in Action::"write", resource in ?resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path, deployment_policies=_ROLES_OF_THE_DEPLOYMENT)
    create_space(served.identity, name="front", actor="t")
    return served


def _administrator(served: ServedAccounts) -> Any:
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _give(browser: Any, served: ServedAccounts, subject: str, role: str, *, space: str | None) -> Any:
    address = f"/admin/api/access/engagement-roles/account/{subject}/{role}"
    return browser.put(address, params={"space": space} if space else None, headers=served.page_headers)


@pytest.mark.parametrize("role", [WRITER, ADMIN, "drafter"])
def test_a_role_that_writes_is_refused_on_a_space_and_nothing_is_assigned(served: ServedAccounts, role: str) -> None:
    olga, ada = _administrator(served), account(served.identity, "ada", role=None)

    refused = _give(olga, served, ada.id, role, space="front")

    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "role"
    assert olga.get(f"/admin/api/access/accounts/{ada.id}/grants").json()["direct"] == []


@pytest.mark.parametrize("role", [READER, "reviewer"])
def test_a_role_that_reads_is_given_on_a_space(served: ServedAccounts, role: str) -> None:
    olga, ada = _administrator(served), account(served.identity, "ada", role=None)

    assert _give(olga, served, ada.id, role, space="front").status_code in (200, 204)


@pytest.mark.parametrize("role", [WRITER, ADMIN, "drafter"])
def test_the_same_role_is_given_on_the_engagement(served: ServedAccounts, role: str) -> None:
    olga, ada = _administrator(served), account(served.identity, "ada", role=None)

    assert _give(olga, served, ada.id, role, space=None).status_code in (200, 204)


def test_what_a_role_would_let_its_holder_do_is_asked_of_the_policy_set(served: ServedAccounts) -> None:
    on_the_space = GrantScope(ENGAGEMENT, "front")

    assert served.access.writes_through(Grant("account", "usr_x", WRITER, on_the_space))
    assert served.access.writes_through(Grant("account", "usr_x", WRITER, GrantScope(space="front")))
    assert not served.access.writes_through(Grant("account", "usr_x", READER, on_the_space))
    assert not served.access.writes_through(Grant("account", "usr_x", WRITER, GrantScope(ENGAGEMENT)))
    assert served.access.writes_through(Grant("group", "grp_x", WRITER, on_the_space)), "a group's members write too"
