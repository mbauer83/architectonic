"""The engagement a request is about is in its address, and exists only for those who read it. [4b.1a, 4b.2]

One backend serves two engagements. Ada reads the first, Bob the second. Each gets their own engagement's
content at `/e/<engagement>/…` and "not found" at the other's — the same answer an engagement that is
not served gives, so an address tells nobody which engagements there are.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.config.repo_paths import DIAGRAM_CATALOG, RENDERED
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.search_visibility_fixtures import entity_md, write_file

OTHER = "ENG-B"
IN_FIRST = "REQ@1000000401.InA.only-in-the-first"
IN_OTHER = "REQ@1000000402.InB.only-in-the-other"


def _engagement(tmp_path: Path, name: str, artifact_id: str) -> _served.ServedEngagement:
    root = tmp_path / "engagements" / name / "architecture-repository"
    write_file(
        root / "model" / "motivation" / "requirement" / f"{artifact_id}.md",
        entity_md(artifact_id, "requirement", f"Requirement of {name}"),
    )
    return _served.ServedEngagement(name, ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root)


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path / "accounts")
    _served.serve(_engagement(tmp_path, ENGAGEMENT, IN_FIRST))
    _served.serve(_engagement(tmp_path, OTHER, IN_OTHER), beside_the_others=True)
    account(served.identity, "ada", role=READER)
    bob = account(served.identity, "bob", role=None)
    assign_role(served.identity, Grant("account", bob.id, READER, GrantScope(OTHER)), actor="t", now=NOW)
    return served


def _as(served: ServedAccounts, login: str) -> TestClient:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _entities(browser: TestClient, engagement: str) -> set[str]:
    answer = browser.get(f"/e/{engagement}/api/entities")
    assert answer.status_code == 200, answer.text
    return {item["artifact_id"] for item in answer.json()["items"]}


@pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
class TestEachReadsTheirOwnEngagementAtItsAddress:
    def test_the_address_decides_which_repository_answers(self, served: ServedAccounts) -> None:
        assert _entities(_as(served, "ada"), ENGAGEMENT) == {IN_FIRST}
        assert _entities(_as(served, "bob"), OTHER) == {IN_OTHER}

    def test_an_item_of_one_is_not_found_under_the_other(self, served: ServedAccounts) -> None:
        bob = _as(served, "bob")

        assert bob.get(f"/e/{OTHER}/api/entities/{IN_OTHER}").status_code == 200
        assert bob.get(f"/e/{OTHER}/api/entities/{IN_FIRST}").status_code == 404

    def test_a_tag_one_engagement_gave_does_not_answer_for_the_other(self, served: ServedAccounts) -> None:
        """SC12: a conditional read's validator includes the engagement, so a reader of both is never told
        that one engagement's answer is still current for the other."""
        carol = account(served.identity, "carol", role=READER)
        assign_role(served.identity, Grant("account", carol.id, READER, GrantScope(OTHER)), actor="t", now=NOW)
        reader_of_both = _as(served, "carol")
        tag = reader_of_both.get(f"/e/{ENGAGEMENT}/api/entities").headers["etag"]

        same = reader_of_both.get(f"/e/{ENGAGEMENT}/api/entities", headers={"If-None-Match": tag})
        other = reader_of_both.get(f"/e/{OTHER}/api/entities", headers={"If-None-Match": tag})

        assert same.status_code == 304
        assert other.status_code == 200 and IN_OTHER in other.text

    def test_a_rendered_image_is_served_from_the_addressed_engagement_only(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        """SC13: two engagements may hold an image of the same name. Each address serves its own, and an
        engagement the caller does not read serves none, whichever name is asked for."""
        name = "ADG@1000000403.Img.same-name.png"
        for engagement in (ENGAGEMENT, OTHER):
            write_file(
                tmp_path / "engagements" / engagement / "architecture-repository"
                / DIAGRAM_CATALOG / RENDERED / name,
                f"picture of {engagement}",
            )
        carol = account(served.identity, "carol", role=READER)
        assign_role(served.identity, Grant("account", carol.id, READER, GrantScope(OTHER)), actor="t", now=NOW)
        reader_of_both, ada = _as(served, "carol"), _as(served, "ada")

        pictures = {e: reader_of_both.get(f"/e/{e}/api/diagram-images/{name}") for e in (ENGAGEMENT, OTHER)}

        assert {e: (a.status_code, a.text) for e, a in pictures.items()} == {
            ENGAGEMENT: (200, f"picture of {ENGAGEMENT}"), OTHER: (200, f"picture of {OTHER}"),
        }
        assert ada.get(f"/e/{OTHER}/api/diagram-images/{name}").status_code == 404

    def test_the_role_that_counts_is_the_addressed_engagements(self, served: ServedAccounts) -> None:
        mask = _as(served, "bob").get(f"/e/{OTHER}/api/access/me").json()["mask"]

        assert {cell["repository"] for cell in mask["cells"] if cell["read"]} >= {OTHER}
        assert not [cell for cell in mask["cells"] if cell["repository"] == ENGAGEMENT and cell["read"]]


class TestTheCallerIsToldWhichEngagementsTheyRead:
    """[4b.2] What a switcher lists, and nothing a caller could not open."""

    def test_each_is_listed_their_own(self, served: ServedAccounts) -> None:
        assert _as(served, "ada").get("/api/access/me").json()["engagements"] == [ENGAGEMENT]
        assert _as(served, "bob").get("/api/access/me").json()["engagements"] == [OTHER]

    def test_an_owner_is_listed_all_of_them_in_the_order_they_are_served(self, served: ServedAccounts) -> None:
        account(served.identity, "olga", administrator=True, role=None)

        assert _as(served, "olga").get("/api/access/me").json()["engagements"] == [ENGAGEMENT, OTHER]

    def test_nobody_is_listed_none(self, served: ServedAccounts) -> None:
        state = served.client().get("/api/access/me").json()

        assert state["authenticated"] is False and state["engagements"] == []

    def test_the_answer_names_the_engagement_it_is_about(self, served: ServedAccounts) -> None:
        bob = _as(served, "bob")

        assert bob.get(f"/e/{OTHER}/api/access/me").json()["engagement"] == OTHER
        assert bob.get("/api/access/me").json()["engagement"] is None, "several are served and none was addressed"


class TestAnEngagementExistsOnlyForItsReaders:
    def test_one_the_caller_reads_nothing_of_answers_as_one_that_is_not_served(self, served: ServedAccounts) -> None:
        ada = _as(served, "ada")

        unreadable, unserved = ada.get(f"/e/{OTHER}/api/entities"), ada.get("/e/ENG-NOWHERE/api/entities")

        assert (unreadable.status_code, unserved.status_code) == (404, 404)
        assert unreadable.json()["detail"]["code"] == unserved.json()["detail"]["code"] == "not_found"
        assert unreadable.json()["detail"]["message"] == unserved.json()["detail"]["message"]

    def test_that_holds_for_every_operation_under_it_not_only_reads_of_content(self, served: ServedAccounts) -> None:
        ada = _as(served, "ada")

        for path in ("/api/stats", "/api/access/me", "/api/sync/status", "/api/modules"):
            assert ada.get(f"/e/{OTHER}/{path.lstrip('/')}").status_code == 404, path
            assert ada.get(f"/e/ENG-NOWHERE/{path.lstrip('/')}").status_code == 404, path

    def test_nobody_is_asked_to_log_in_whichever_name_the_address_carries(self, served: ServedAccounts) -> None:
        nobody = served.client()

        answers = {nobody.get(f"/e/{name}/api/entities").status_code for name in (ENGAGEMENT, OTHER, "ENG-NOWHERE")}

        assert answers == {401}


class TestAnAddressWithoutAnEngagement:
    def test_where_several_are_served_content_is_not_found_and_the_account_is_still_reachable(
        self, served: ServedAccounts,
    ) -> None:
        ada = _as(served, "ada")

        assert ada.get("/api/entities").status_code == 404
        assert ada.get("/api/access/me").status_code == 200

    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_where_one_is_served_it_means_that_one_and_so_does_its_own_address(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path / "accounts")
        _served.serve(_engagement(tmp_path, ENGAGEMENT, IN_FIRST))
        account(served.identity, "ada", role=READER)
        ada = _as(served, "ada")

        plain = {item["artifact_id"] for item in ada.get("/api/entities").json()["items"]}

        assert plain == _entities(ada, ENGAGEMENT) == {IN_FIRST}

    def test_what_is_not_an_engagement_address_is_left_alone(self, served: ServedAccounts) -> None:
        ada = _as(served, "ada")

        assert ada.get("/e/").status_code in (200, 404)
        assert ada.get("/e/..%2Fapi/entities").status_code in (200, 404)
        assert ada.get("/health").status_code == 200
