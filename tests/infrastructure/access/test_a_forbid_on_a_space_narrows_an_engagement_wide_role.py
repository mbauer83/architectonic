"""A deployment policy that forbids reading a space holds for a reader of the whole engagement too. [B204]

The preview of a policy set tells a system administrator, cell by cell, who loses what. A `forbid` on
`resource in Space::"back"` shows a reader of the engagement losing what the space `back` holds — and
that is what reading must then do. Before, the reader still read it: the engagement-wide cell, which the
forbid does not name, admitted the whole engagement first, so the evaluation contradicted the preview.

A space's cell decides what that space holds; the engagement-wide cell decides the rest. A type a
policy withholds in one space only is withheld there only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.scoped_corpus import OPEN_A, OPEN_DOC, SHUT_A, SHUT_DOC, two_group_repository

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
_BACK_IS_READ_BY_NOBODY = '''
@id("back-is-read-by-nobody")
forbid(principal, action in Action::"read", resource in Space::"back");
'''
_BACK_REQUIREMENTS_ARE_READ_BY_NOBODY = '''
@id("back-requirements-are-read-by-nobody")
forbid(principal, action in Action::"read", resource in Space::"back")
when { resource is Collection && resource.type == "requirement" };
'''


@pytest.fixture
def served(tmp_path: Path) -> tuple[ServedAccounts, Path]:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = out_of_the_way_of_the_limits(serving_accounts(
        tmp_path / "accounts", spaces=lambda: _SPACES, entity_types=lambda _engagement: {"requirement"},
    ))
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)
    account(accounts.identity, "owner", role=None, administrator=True)
    account(accounts.identity, "grace", role=READER)
    return accounts, root


def _signed_in(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _activated(served: ServedAccounts, policies: str) -> dict[str, Any]:
    owner = _signed_in(served, "owner")
    preview = owner.post("/admin/api/access/policy-set/preview", json={"policies": policies},
                         headers=served.page_headers)
    assert preview.status_code == 200, preview.text
    put = owner.put("/admin/api/access/policy-set", json={"policies": policies}, headers=served.page_headers)
    assert put.status_code == 200, put.text
    return preview.json()


def _lost_by_the_reader(preview: dict[str, Any]) -> set[tuple[str | None, str]]:
    return {
        (change["space"], change["kind"]) for change in preview["lost"]
        if change["subject"].endswith("grace") or change["subject"] == f"a {READER} of the engagement"
    }


def test_a_forbid_on_a_space_takes_from_an_engagement_reader_what_the_preview_says(
    served: tuple[ServedAccounts, Path],
) -> None:
    accounts, _root = served
    preview = _activated(accounts, _BACK_IS_READ_BY_NOBODY)
    grace = _signed_in(accounts, "grace")

    assert ("back", "entity") in _lost_by_the_reader(preview), preview["lost"]
    assert (None, "entity") not in _lost_by_the_reader(preview)
    assert grace.get(f"/api/entities/{SHUT_A}").status_code == 404
    assert grace.get(f"/api/documents/{SHUT_DOC}").status_code == 404
    assert grace.get(f"/api/entities/{OPEN_A}").status_code == 200, "the rest of the engagement is still read"
    assert grace.get(f"/api/documents/{OPEN_DOC}").status_code == 200
    assert SHUT_A not in grace.get("/api/entities", params={"limit": 200}).text


def test_a_type_withheld_in_one_space_is_withheld_there_only(served: tuple[ServedAccounts, Path]) -> None:
    accounts, _root = served
    _activated(accounts, _BACK_REQUIREMENTS_ARE_READ_BY_NOBODY)
    grace = _signed_in(accounts, "grace")

    assert grace.get(f"/api/entities/{SHUT_A}").status_code == 404
    assert grace.get(f"/api/entities/{OPEN_A}").status_code == 200
    assert grace.get(f"/api/documents/{SHUT_DOC}").status_code == 200, "only requirements are withheld there"
