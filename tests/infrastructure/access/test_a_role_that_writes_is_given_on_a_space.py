"""A role that lets its holder change content is given on a space, and holds there and nowhere else. [4.6, I-20]

It was refused at assignment while a write was confined only for some operations: a role that says "you
may" to someone for whom nothing then works is worse than none. Every write a role in a space is let
through to now publishes through a transaction that is judged against the writer's spaces
(`operations.confined_writes`), and the others are refused to such a role by the decision — so the role
is given, by the route an administrator uses, and what its holder can then do is asked here end to end.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.scoped_corpus import OPEN_A, SHUT_A, two_group_repository

_ROLES_OF_THE_DEPLOYMENT = '''
@id("role-drafter")
permit(principal in ?principal, action in Action::"write", resource in ?resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''
_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
_EDIT = {"summary": "Described by Ada.", "dry_run": False}


@pytest.fixture
def served(tmp_path: Path) -> tuple[ServedAccounts, Path, Any]:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = serving_accounts(
        tmp_path / "accounts", spaces=lambda: _SPACES, deployment_policies=_ROLES_OF_THE_DEPLOYMENT,
    )
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)
    account(accounts.identity, "olga", administrator=True, role=None)
    olga = accounts.client()
    assert accounts.log_in(olga, "olga").status_code == 200
    return accounts, root, olga


def _role(olga: Any, accounts: ServedAccounts, method: str, subject: str, role: str, *, space: str | None) -> Any:
    address = f"/admin/api/access/engagement-roles/account/{subject}/{role}"
    return getattr(olga, method)(address, params={"space": space} if space else None, headers=accounts.page_headers)


@pytest.mark.parametrize("role", [WRITER, ADMIN, "drafter", READER])
def test_a_role_is_given_on_a_space_whatever_it_lets_its_holder_do(
    served: tuple[ServedAccounts, Path, Any], role: str,
) -> None:
    accounts, _root, olga = served
    ada = account(accounts.identity, "ada", role=None)

    given = _role(olga, accounts, "put", ada.id, role, space="front")

    assert given.status_code in (200, 204), given.text
    [held] = olga.get(f"/admin/api/access/accounts/{ada.id}/grants").json()["direct"]
    assert (held["role"], held["space"]) == (role, "front")


def test_its_holder_writes_that_space_and_no_other_until_it_is_taken_away(
    served: tuple[ServedAccounts, Path, Any],
) -> None:
    accounts, root, olga = served
    ada = account(accounts.identity, "ada", role=None)
    browser = accounts.client()
    assert accounts.log_in(browser, "ada").status_code == 200

    def edits(artifact_id: str) -> Any:
        return browser.patch(f"/api/entities/{artifact_id}", json=_EDIT, headers=accounts.page_headers)

    assert edits(OPEN_A).status_code in (401, 403, 404), "before the role is given she writes nothing"

    assert _role(olga, accounts, "put", ada.id, WRITER, space="front").status_code in (200, 204)
    hers, theirs = edits(OPEN_A), edits(SHUT_A)

    assert hers.status_code == 200 and hers.json()["wrote"], hers.text
    [stored] = list((root / "projects" / "open").rglob(f"{OPEN_A}.md"))
    assert "Described by Ada." in stored.read_text()
    assert theirs.status_code >= 400, theirs.text
    [other] = list((root / "projects" / "closed").rglob(f"{SHUT_A}.md"))
    assert "Described by Ada." not in other.read_text()

    assert _role(olga, accounts, "delete", ada.id, WRITER, space="front").status_code in (200, 204)
    assert edits(OPEN_A).status_code in (401, 403, 404), "and nothing again once it is taken away"
