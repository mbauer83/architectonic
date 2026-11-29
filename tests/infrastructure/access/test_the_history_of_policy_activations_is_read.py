"""Who changed what the deployment permits, and when, read back. [G21]

Every activation is kept. A system administrator reads the list, newest first, and the policy text of
any one of them — which is how a set that was replaced is found again. It says what the deployment
permits and who decided so, and is theirs alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN
from src.infrastructure.access.sqlite_policy_activations import SqlitePolicyActivations
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_POLICY_SET = "/admin/api/access/policy-set"
_ACTIVATIONS = f"{_POLICY_SET}/activations"
_FIRST = '''
@id("diagrams-are-read-only")
forbid(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
'''
_SECOND = '''
@id("documents-are-read-only")
forbid(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    kept = SqlitePolicyActivations(tmp_path / "identity" / "access-policies.sqlite3")
    return serving_accounts(tmp_path, activations=kept)


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _activated(served: ServedAccounts, browser: Any, *sets: str) -> None:
    for policies in sets:
        put = browser.put(_POLICY_SET, json={"policies": policies}, headers=served.page_headers)
        assert put.status_code == 200, put.text


def test_each_activation_is_listed_newest_first_with_who_made_it(served: ServedAccounts) -> None:
    olga = _as(served, "olga", administrator=True, role=None)
    before = olga.get(_ACTIVATIONS).json()["total"]
    _activated(served, olga, _FIRST, _SECOND)

    listed = olga.get(_ACTIVATIONS)

    assert listed.status_code == 200, listed.text
    newest, earlier, *_older = listed.json()["items"]
    assert listed.json()["total"] == before + 2
    assert int(newest["id"]) > int(earlier["id"])
    assert (newest["in_force"], earlier["in_force"]) == (True, False)
    me = olga.get("/api/access/me").json()["principal"]["id"]
    assert newest["by"] == earlier["by"] == me
    assert newest["policy_digest"] != earlier["policy_digest"]


def test_the_text_of_a_replaced_set_is_read_by_its_activation(served: ServedAccounts) -> None:
    olga = _as(served, "olga", administrator=True, role=None)
    _activated(served, olga, _FIRST, _SECOND)
    newest, earlier, *_older = olga.get(_ACTIVATIONS).json()["items"]

    replaced = olga.get(f"{_ACTIVATIONS}/{earlier['id']}")
    in_force = olga.get(f"{_ACTIVATIONS}/{newest['id']}")

    assert replaced.status_code == in_force.status_code == 200
    assert replaced.json()["policies"] == _FIRST and in_force.json()["policies"] == _SECOND
    assert in_force.json()["policies"] == olga.get(_POLICY_SET).json()["policies"]
    assert replaced.json()["policy_digest"] == earlier["policy_digest"]


def test_an_activation_that_never_was_is_not_found(served: ServedAccounts) -> None:
    olga = _as(served, "olga", administrator=True, role=None)

    for unknown in ("999999", "not-a-number", "0"):
        assert olga.get(f"{_ACTIVATIONS}/{unknown}").status_code == 404, unknown


def test_an_admin_of_the_engagement_reads_neither(served: ServedAccounts) -> None:
    olga = _as(served, "olga", administrator=True, role=None)
    _activated(served, olga, _FIRST)
    [newest, *_] = olga.get(_ACTIVATIONS).json()["items"]
    erin = _as(served, "erin", role=ADMIN)

    assert erin.get(_ACTIVATIONS).status_code == 403
    assert erin.get(f"{_ACTIVATIONS}/{newest['id']}").status_code == 403
