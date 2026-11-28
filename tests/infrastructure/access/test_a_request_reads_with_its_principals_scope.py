"""What a request reads of the repository is what its principal's roles reach. [4.3, 4.4, 4.7]

The engagement has two spaces, each holding one group of every kind. Ada has a role in one of them and
none on the engagement; Grace reads the engagement, under a deployment policy that keeps documents from
every reader.

Grace asks the served application over HTTP: her answers hold everything but documents, which are absent
from lists, from search and from the counts, and not found by id. Ada's scope is the groups her space
holds; the repository a unit of work bound to it is handed holds those and nothing else. (Her requests
over HTTP are still refused at the operation, which decides a read against the engagement as a whole
until the decision is made on the artifact's own space.)
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import (
    NOTHING,
    UNRESTRICTED,
    Readable,
    VisibilityScope,
    reader_scope,
    reading_with,
)
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import (
    CROSSING,
    OPEN_A,
    OPEN_B,
    OPEN_DOC,
    OPEN_VIEW,
    SHUT_A,
    SHUT_DOC,
    SHUT_VIEW,
    two_group_repository,
)

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}


_NO_DOCUMENTS = '''
@id("documents-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.kind == ArtifactKind::"document" };
'''


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    served = serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES, deployment_policies=_NO_DOCUMENTS)
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)
    ada = account(served.identity, "ada", role=None)
    assign_role(
        served.identity, Grant("account", ada.id, READER, GrantScope(ENGAGEMENT, "front")), actor="t", now=NOW,
    )
    account(served.identity, "grace", role=READER)
    return served


def _principal(served: ServedAccounts, login: str) -> Principal:
    with served.identity.store.reading() as view:
        found = view.account_by_login(login)
    assert found is not None
    return Principal(found.id, SessionCredential("ses_1"))


def _as(served: ServedAccounts, login: str) -> TestClient:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(browser: TestClient, path: str) -> set[str]:
    answer = browser.get(path)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    return {item["artifact_id"] for item in (body["items"] if isinstance(body, dict) else body)}


class TestOverHttpAKindTheReaderIsDenied:
    def test_is_absent_from_search_and_the_counts(self, served: ServedAccounts) -> None:
        grace = _as(served, "grace")

        found = grace.get("/api/search", params={"q": "widget", "limit": 50})
        stats = grace.get("/api/stats")

        assert found.status_code == 200 and OPEN_A in found.text and SHUT_A in found.text
        assert OPEN_DOC not in found.text and SHUT_DOC not in found.text
        assert stats.status_code == 200
        assert (stats.json()["entities"], stats.json()["documents"]) == (4, 0)

    def test_everything_else_is_read_as_before(self, served: ServedAccounts) -> None:
        grace = _as(served, "grace")

        assert _listed(grace, "/api/entities") >= {OPEN_A, OPEN_B, SHUT_A}
        assert _listed(grace, "/api/diagrams") >= {OPEN_VIEW, SHUT_VIEW}
        assert grace.get(f"/api/entities/{SHUT_A}").status_code == 200

    def test_a_reader_of_everything_is_not_filtered_at_all(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path / "plain")
        linus = account(served.identity, "linus", role=READER)

        assert served.access.visibility_of(Principal(linus.id, SessionCredential("ses_1"))).is_unrestricted


class TestAReaderOfOneSpace:
    def test_is_never_taken_for_a_reader_of_everything(self, tmp_path: Path) -> None:
        """With no policy that restricts the baseline, the engagement is the only thing that does."""
        served = serving_accounts(tmp_path / "plain", spaces=lambda: _SPACES)
        ada = account(served.identity, "ada", role=None)
        front = GrantScope(ENGAGEMENT, "front")
        assign_role(served.identity, Grant("account", ada.id, READER, front), actor="t", now=NOW)

        scope = served.access.visibility_of(Principal(ada.id, SessionCredential("ses_1")))

        assert not scope.is_unrestricted
        assert scope.admits("engagement", "entity", "open") and not scope.admits("engagement", "entity", "closed")

    def test_reads_the_groups_that_space_holds(self, served: ServedAccounts) -> None:
        scope = served.access.visibility_of(_principal(served, "ada"))

        assert scope.readable is not None
        assert Readable("engagement", "entity", frozenset({"open"})) in scope.readable
        assert not scope.admits("engagement", "entity", "closed")
        assert not scope.admits("engagement", "entity", "uncategorized"), "content in no space needs the engagement"
        assert not scope.admits("engagement", "document", "open"), "the deployment's forbid reaches a space too"

    def test_is_handed_a_repository_holding_that_and_nothing_else(self, served: ServedAccounts) -> None:
        ada = _principal(served, "ada")

        with reading_with(lambda: served.access.visibility_of(ada)):
            repo = state.get_repo()
            entities = {record.artifact_id for record in repo.list_entities()}
            diagrams = {record.artifact_id for record in repo.list_diagrams()}
            crossing = repo.get_connection(CROSSING)
            hidden = repo.get_entity(SHUT_A)

        assert (entities, diagrams) == ({OPEN_A, OPEN_B}, {OPEN_VIEW})
        assert crossing is None and hidden is None
        assert state.get_repo().get_entity(SHUT_A) is not None, "outside the unit of work nothing is bound"


class TestTheScopeOfAUnitOfWork:
    def test_nobody_reads_nothing(self, served: ServedAccounts) -> None:
        assert served.access.visibility_of(None) == NOTHING

    def test_work_nobody_bound_a_reader_for_is_the_systems(self) -> None:
        assert reader_scope().is_unrestricted

    def test_the_scope_is_asked_once_and_only_when_something_reads(self) -> None:
        asked: list[int] = []

        def scope_of() -> VisibilityScope:
            asked.append(1)
            return NOTHING

        with reading_with(scope_of):
            assert asked == []
            assert reader_scope() == NOTHING and reader_scope() == NOTHING

        assert asked == [1]
        assert reader_scope().is_unrestricted
