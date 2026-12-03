"""A system administrator checks a repository, attaches it held to the check's digest, and detaches it
with its name typed. [G19; 4b.5, 4b.5a, EN.1–EN.3]

The check keeps nothing; the add attaches only what was checked, refuses what the check refused, and
attaches an upgradable repository read-only; the attachment is served at the next start too. Detaching
stops serving it and leaves its repository where it was.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from src.application.access.default_policies import READER
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.engagement_inspection import GitSource
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend import engagement_attachments
from src.infrastructure.backend.engagement_attachments import attached_engagements_to_serve
from src.infrastructure.backend.served_engagements import stop_serving
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.engagement_repo_template import create_engagement_repo
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_ENGAGEMENTS = "/admin/api/engagements"


class _CopyingFetcher:
    """The remote: a prepared repository copied where a clone would put it."""

    prepared: Path

    def clone(self, source: GitSource, into: Path) -> None:
        shutil.copytree(self.prepared, into, symlinks=True)

    def discard(self, root: Path) -> None:
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[ServedAccounts]:
    served = serving_accounts(tmp_path / "accounts")
    first = create_engagement_repo(tmp_path / "start" / ENGAGEMENT)
    _served.serve(_served.ServedEngagement(
        ENGAGEMENT, ArtifactRepository(shared_artifact_index(first), scope=UNRESTRICTED), first,
    ))
    monkeypatch.setattr(engagement_attachments, "load_workspace_config", lambda start=None: (tmp_path, {}))
    monkeypatch.setattr(engagement_attachments, "HardenedGitFetcher", _CopyingFetcher)
    account(served.identity, "olga", administrator=True, role=None)
    yield served
    for engagement in _served.served():
        if engagement.name != ENGAGEMENT:
            stop_serving(engagement.name)


def _olga(served: ServedAccounts) -> TestClient:
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _repository(tmp_path: Path, name: str) -> Path:
    return create_engagement_repo(tmp_path / "engagements" / name / "architecture-repository")


def _folder(name: str) -> dict[str, Any]:
    return {"name": name, "source": {"kind": "folder", "path": f"{name}/architecture-repository"}}


def _check(browser: TestClient, served: ServedAccounts, offer: dict[str, Any]) -> Any:
    return browser.post(f"{_ENGAGEMENTS}?check=true", json=offer, headers=served.page_headers)


def _add(browser: TestClient, served: ServedAccounts, offer: dict[str, Any], digest: str | None) -> Any:
    return browser.post(_ENGAGEMENTS, json={**offer, "expected_digest": digest}, headers=served.page_headers)


def _names(browser: TestClient) -> dict[str, dict[str, Any]]:
    return {row["name"]: row for row in browser.get(_ENGAGEMENTS).json()["items"]}


class TestTheCheck:
    def test_answers_the_outcome_and_a_digest_and_attaches_nothing(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        _repository(tmp_path, "ENG-B")
        olga = _olga(served)

        checked = _check(olga, served, _folder("ENG-B"))

        assert checked.status_code == 200, checked.text
        assert (checked.json()["outcome"], checked.json()["format"]["standing"]) == ("current", "current")
        assert len(checked.json()["digest"]) == 64
        assert "ENG-B" not in _names(olga)

    def test_of_a_remote_repository_leaves_no_clone_behind(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        _CopyingFetcher.prepared = create_engagement_repo(tmp_path / "remote" / "r")
        offer = {"name": "ENG-C", "source": {"kind": "git", "url": "https://git.example/c.git", "branch": "main"}}

        checked = _check(_olga(served), served, offer)

        assert checked.json()["outcome"] == "current", checked.text
        assert not any((tmp_path / "engagements" / ".attaching").glob("*"))


class TestTheAdd:
    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_attaches_what_was_checked_and_serves_it_at_its_address(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        _repository(tmp_path, "ENG-B")
        olga = _olga(served)
        digest = _check(olga, served, _folder("ENG-B")).json()["digest"]

        added = _add(olga, served, _folder("ENG-B"), digest)

        assert added.status_code == 201, added.text
        row = _names(olga)["ENG-B"]
        assert (row["origin"], row["address"], row["read_only"]) == ("attached", "/e/ENG-B/", False)
        assert olga.get("/e/ENG-B/api/entities").status_code == 200
        assert _names(olga)[ENGAGEMENT]["origin"] == "start"

    def test_of_a_remote_repository_clones_it_into_its_own_folder(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        _CopyingFetcher.prepared = create_engagement_repo(tmp_path / "remote" / "r")
        offer = {"name": "ENG-C", "source": {"kind": "git", "url": "https://git.example/c.git", "branch": "main"}}
        olga = _olga(served)

        added = _add(olga, served, offer, _check(olga, served, offer).json()["digest"])

        assert added.status_code == 201, added.text
        assert (tmp_path / "engagements" / "ENG-C" / "architecture-repository" / "model").is_dir()

    def test_names_its_check_and_is_refused_when_the_repository_changed_since(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        root = _repository(tmp_path, "ENG-B")
        olga = _olga(served)
        digest = _check(olga, served, _folder("ENG-B")).json()["digest"]
        (root / "docs" / "slipped-in.md").write_text("after the check")

        assert _add(olga, served, _folder("ENG-B"), None).status_code == 422
        stale = _add(olga, served, _folder("ENG-B"), digest)

        assert stale.status_code == 409 and "checked" in stale.json()["detail"]["message"]
        assert "ENG-B" not in _names(olga)

    def test_does_not_attach_what_its_check_refused(self, served: ServedAccounts, tmp_path: Path) -> None:
        root = _repository(tmp_path, "ENG-B")
        (root / "model" / "out.md").symlink_to("/etc/passwd")
        olga = _olga(served)
        checked = _check(olga, served, _folder("ENG-B")).json()
        assert checked["outcome"] == "refused"

        refused = _add(olga, served, _folder("ENG-B"), checked["digest"])

        assert refused.status_code == 409
        assert "ENG-B" not in _names(olga)

    def test_attaches_an_upgradable_repository_read_only(self, served: ServedAccounts, tmp_path: Path) -> None:
        root = _repository(tmp_path, "ENG-B")
        shutil.rmtree(root / ".arch-repo" / "schemata")  # the step that ensures them is due
        olga = _olga(served)
        checked = _check(olga, served, _folder("ENG-B")).json()
        assert (checked["outcome"], checked["read_only"]) == ("upgradable", True)

        added = _add(olga, served, _folder("ENG-B"), checked["digest"])

        assert added.status_code == 201, added.text
        assert added.json()["read_only"] is True
        found = _served.find("ENG-B")
        assert found is not None and found.read_only

    def test_is_served_again_at_the_next_start(self, served: ServedAccounts, tmp_path: Path) -> None:
        _repository(tmp_path, "ENG-B")
        olga = _olga(served)
        _add(olga, served, _folder("ENG-B"), _check(olga, served, _folder("ENG-B")).json()["digest"])

        again = attached_engagements_to_serve(served.access, {ENGAGEMENT: tmp_path}, _refuse)

        assert [(name, read_only) for name, _, read_only in again] == [("ENG-B", False)]

    def test_refuses_a_name_in_use_and_a_folder_outside_the_directory(self, served: ServedAccounts) -> None:
        olga = _olga(served)

        taken = _check(olga, served, {"name": ENGAGEMENT, "source": {"kind": "folder", "path": "x"}})
        outside = _check(olga, served, {"name": "ENG-X", "source": {"kind": "folder", "path": "../start"}})

        assert taken.status_code == outside.status_code == 422
        assert taken.json()["detail"]["details"]["field_errors"][0]["field"] == "name"


    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_attaches_one_too_old_to_open_pending_its_upgrade_and_opens_it_once_accepted(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        root = _repository(tmp_path, "ENG-B")
        (root / ".arch-repo" / "groups.yaml").write_text(
            "model-projects:\n- slug: core\n  id: GRP@1782219058.rSYVsT\n  name: Core\n"
            "  meta_ontology: archimate-next\n",
        )
        olga = _olga(served)
        checked = _check(olga, served, _folder("ENG-B")).json()
        assert checked["outcome"] == "upgradable"

        added = _add(olga, served, _folder("ENG-B"), checked["digest"])

        assert added.status_code == 201, added.text
        assert (added.json()["pending_upgrade"], added.json()["read_only"]) == (True, True)
        assert _served.find("ENG-B") is None, "not opened, not indexed, not served"
        assert _names(olga)["ENG-B"]["pending_upgrade"] is True
        review = olga.get("/admin/api/engagements/ENG-B/upgrade").json()
        assert "group-meta-ontology-archimate-4-rename" in {step["step_id"] for step in review["steps"]}

        accepted = olga.post("/admin/api/engagements/ENG-B/upgrade", headers=served.page_headers,
                             json={"decision": "accept", "expected_digest": review["digest"]})

        assert accepted.status_code == 200, accepted.text
        found = _served.find("ENG-B")
        assert found is not None and not found.read_only
        assert _names(olga)["ENG-B"]["pending_upgrade"] is False

    def test_a_name_waiting_for_its_upgrade_is_taken(self, served: ServedAccounts, tmp_path: Path) -> None:
        root = _repository(tmp_path, "ENG-B")
        (root / ".arch-repo" / "groups.yaml").write_text(
            "model-projects:\n- slug: core\n  id: GRP@1782219058.rSYVsT\n  name: Core\n"
            "  meta_ontology: archimate-next\n",
        )
        olga = _olga(served)
        _add(olga, served, _folder("ENG-B"), _check(olga, served, _folder("ENG-B")).json()["digest"])

        again = _check(olga, served, _folder("ENG-B"))

        assert again.status_code == 422
        assert again.json()["detail"]["details"]["field_errors"][0]["field"] == "name", "the name, not only its folder"


class TestDetaching:
    @pytest.fixture
    def attached(self, served: ServedAccounts, tmp_path: Path) -> TestClient:
        _repository(tmp_path, "ENG-B")
        olga = _olga(served)
        digest = _check(olga, served, _folder("ENG-B")).json()["digest"]
        assert _add(olga, served, _folder("ENG-B"), digest).status_code == 201
        return olga

    def test_is_previewed_and_needs_the_name_typed(self, attached: TestClient, served: ServedAccounts) -> None:
        held = attached.post("/admin/api/spaces", json={
            "name": "all-of-b", "members": [{"engagement": "ENG-B", "kind": None, "group": None}],
        }, headers=served.page_headers)
        assert held.status_code == 201, held.text

        preview = attached.delete(f"{_ENGAGEMENTS}/ENG-B?preview=true", headers=served.page_headers)

        assert preview.status_code == 200 and preview.json()["name"] == "ENG-B"
        assert preview.json()["spaces"] == _names(attached)["ENG-B"]["spaces"] == ["all-of-b"]
        assert attached.delete(f"{_ENGAGEMENTS}/ENG-B", headers=served.page_headers).status_code == 422
        assert "ENG-B" in _names(attached)

    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_stops_serving_it_and_leaves_its_repository(
        self, attached: TestClient, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        detached = attached.delete(f"{_ENGAGEMENTS}/ENG-B?confirm=ENG-B", headers=served.page_headers)

        assert detached.status_code == 204, detached.text
        assert "ENG-B" not in _names(attached)
        assert (tmp_path / "engagements" / "ENG-B" / "architecture-repository" / "model").is_dir()
        assert attached_engagements_to_serve(served.access, {}, _refuse) == []
        kinds = {row["kind"] for row in attached.get("/admin/api/access/changes").json()["items"]}
        assert {"engagement-attached", "engagement-detached"} <= kinds

    def test_of_an_engagement_the_start_serves_is_refused(self, attached: TestClient, served: ServedAccounts) -> None:
        refused = attached.delete(f"{_ENGAGEMENTS}/{ENGAGEMENT}?confirm={ENGAGEMENT}", headers=served.page_headers)

        assert refused.status_code == 409
        assert attached.delete(f"{_ENGAGEMENTS}/ENG-Q?confirm=ENG-Q", headers=served.page_headers).status_code == 404


def test_only_a_system_administrator_administers_engagements(served: ServedAccounts, tmp_path: Path) -> None:
    account(served.identity, "ada", role=READER)
    ada = served.client()
    assert served.log_in(ada, "ada").status_code == 200

    assert ada.get(_ENGAGEMENTS).status_code == 403
    assert _check(ada, served, _folder("ENG-B")).status_code == 403


def _refuse(message: str) -> Any:
    raise AssertionError(message)


class TestWhatIsScopedToADetachedEngagement:
    """Is deactivated, not deleted, and active again when the engagement is attached again; what also
    names another engagement is untouched. [owner 2026-11-30 (3)]"""

    def test_roles_and_tokens_of_it_alone_rest_until_it_is_attached_again(
        self, served: ServedAccounts, tmp_path: Path,
    ) -> None:
        from src.application.access.grants import Grant, current_grants  # noqa: PLC0415
        from src.application.identity.roles import assign_role  # noqa: PLC0415
        from src.application.identity.tokens import mint_token, principal_of_token  # noqa: PLC0415
        from src.domain.identity.grant_scope import GrantScope  # noqa: PLC0415
        from src.domain.identity.token_scope import TokenScope  # noqa: PLC0415
        from tests.support.identity_fixtures import NOW  # noqa: PLC0415

        _repository(tmp_path, "ENG-B")
        olga = _olga(served)
        offer = _folder("ENG-B")
        assert _add(olga, served, offer, _check(olga, served, offer).json()["digest"]).status_code == 201
        ada = account(served.identity, "ada", role=READER)
        assign_role(served.identity, Grant("account", ada.id, READER, GrantScope("ENG-B")), actor="t", now=NOW)
        only_b = mint_token(served.identity, ada.id, name="b", scope=TokenScope(engagements=frozenset({"ENG-B"})),
                            now=NOW).text
        both = mint_token(served.identity, ada.id, name="ab",
                          scope=TokenScope(engagements=frozenset({"ENG-B", ENGAGEMENT})), now=NOW).text

        def engagements_held() -> set[str | None]:
            with served.identity.store.reading() as view:
                return {grant.scope.engagement for grant in current_grants(view, NOW) if grant.subject_id == ada.id}

        def admitted(token: str) -> bool:
            return principal_of_token(served.identity, token, source=None, now=NOW) is not None

        preview = olga.delete(f"{_ENGAGEMENTS}/ENG-B?preview=true", headers=served.page_headers).json()
        assert [role["engagement"] for role in preview["roles"]] == ["ENG-B"] and preview["tokens"] == 1
        assert olga.delete(f"{_ENGAGEMENTS}/ENG-B?confirm=ENG-B", headers=served.page_headers).status_code == 204

        assert engagements_held() == {ENGAGEMENT}
        assert (admitted(only_b), admitted(both)) == (False, True)

        again = _check(olga, served, offer).json()["digest"]
        assert _add(olga, served, offer, again).status_code == 201
        assert engagements_held() == {ENGAGEMENT, "ENG-B"}
        assert admitted(only_b)


def test_the_groups_and_assignment_reads_mark_what_a_detached_engagement_deactivated(
    served: ServedAccounts, tmp_path: Path,
) -> None:
    """Owner answer 2026-12-01 (Q2): with the engagement and since when, for the GUI's marker."""
    from src.application.access.grants import Grant  # noqa: PLC0415
    from src.application.identity.accounts import create_group  # noqa: PLC0415
    from src.application.identity.roles import assign_role  # noqa: PLC0415
    from src.domain.identity.grant_scope import GrantScope  # noqa: PLC0415
    from tests.support.identity_fixtures import NOW  # noqa: PLC0415

    _repository(tmp_path, "ENG-B")
    olga = _olga(served)
    offer = _folder("ENG-B")
    assert _add(olga, served, offer, _check(olga, served, offer).json()["digest"]).status_code == 201
    team = create_group(served.identity, name="b-team", scope="engagement", engagement="ENG-B")
    assign_role(served.identity, Grant("group", team.id, READER, GrantScope("ENG-B")), actor="t", now=NOW)

    def marks() -> tuple[object, object]:
        groups = {row["name"]: row for row in olga.get("/admin/api/access/groups").json()["items"]}
        rows = olga.get("/admin/api/access/assignments").json()["items"]
        on_b = [row for row in rows if row["engagement"] == "ENG-B"]
        assert len(on_b) == 1, rows
        return groups["b-team"]["deactivated"], on_b[0]["deactivated"]

    assert marks() == (None, None)
    assert olga.delete(f"{_ENGAGEMENTS}/ENG-B?confirm=ENG-B", headers=served.page_headers).status_code == 204

    group_mark, role_mark = marks()
    assert group_mark == role_mark and group_mark["engagement"] == "ENG-B" and group_mark["since"] > 0  # type: ignore[index]

    assert _add(olga, served, offer, _check(olga, served, offer).json()["digest"]).status_code == 201
    assert marks() == (None, None)
