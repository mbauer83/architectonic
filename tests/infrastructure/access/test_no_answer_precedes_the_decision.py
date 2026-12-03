"""A `304` is an answer, and no answer is given before the authorization decision. [3.5a; SC12]

"What you hold is still current" tells someone whose access was taken away that the content has not
changed. The conditional-read check therefore runs after enforcement, and its tag is bound to the reader's
scope-mask version: a tag from before a change of access, or a tag another principal was given, is no tag.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import remove_role
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.access.sqlite_decision_log import SqliteDecisionLog
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as gui_state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_LIST = "/api/entities"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    root = tmp_path / "engagements" / ENGAGEMENT / "architecture-repository"
    (root / "model").mkdir(parents=True)
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    return serving_accounts(tmp_path)


def _reader(served: ServedAccounts, login: str, *, role: str | None = READER):  # type: ignore[no-untyped-def]
    made = account(served.identity, login, role=role)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made


def test_a_permitted_reader_who_holds_the_current_answer_is_told_so(served: ServedAccounts) -> None:
    browser, _ = _reader(served, "ada")
    tag = browser.get(_LIST).headers["etag"]

    again = browser.get(_LIST, headers={"If-None-Match": tag})

    assert (again.status_code, again.content) == (304, b"")


def test_after_access_is_removed_the_same_tag_gets_a_refusal_and_the_refusal_is_recorded(
    served: ServedAccounts,
) -> None:
    browser, ada = _reader(served, "ada")
    tag = browser.get(_LIST).headers["etag"]

    remove_role(served.identity, Grant("account", ada.id, READER, GrantScope(ENGAGEMENT)), actor="t", now=NOW)
    again = browser.get(_LIST, headers={"If-None-Match": tag})

    assert again.status_code == 403
    log = served.access.decision_log
    assert isinstance(log, SqliteDecisionLog)
    assert [
        (entry.operation_id, entry.outcome) for entry in log.decisions().items if entry.principal_id == ada.id
    ] == [("entities_list_entities", "deny")]


@pytest.mark.verifies("REQ@1796315253.Dpts26c")
def test_a_principal_without_read_who_presents_a_valid_tag_gets_no_304(served: ServedAccounts) -> None:
    reader, _ = _reader(served, "ada")
    tag = reader.get(_LIST).headers["etag"]
    outsider, _ = _reader(served, "grace", role=None)

    answer = outsider.get(_LIST, headers={"If-None-Match": tag})

    assert answer.status_code == 403


def test_a_tag_one_reader_was_given_is_not_a_tag_for_another(served: ServedAccounts) -> None:
    ada, _ = _reader(served, "ada")
    grace, _ = _reader(served, "grace")
    tag = ada.get(_LIST).headers["etag"]

    answer = grace.get(_LIST, headers={"If-None-Match": tag})

    assert answer.status_code == 200
    assert answer.headers["etag"] != tag


def test_a_refused_request_is_given_no_tag(served: ServedAccounts) -> None:
    outsider, _ = _reader(served, "grace", role=None)

    assert "etag" not in outsider.get(_LIST).headers


@pytest.mark.verifies("REQ@1796315253.Dpts26c")
def test_the_304_is_decided_after_enforcement_whatever_the_tag_covers(served: ServedAccounts) -> None:
    """The tag's binding to the reader already refuses a stale tag; the order is what holds if a later
    change to the tag does not."""
    from src.infrastructure.backend.read_model_caching import answer_not_modified
    from src.infrastructure.rest.enforcement import enforce_operation

    order = [dependency.dependency for dependency in served.app.router.dependencies]

    assert order.index(enforce_operation) < order.index(answer_not_modified)
