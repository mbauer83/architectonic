"""The groups that file assurance analyses belong to the engagement they were made in.

Old behaviour: a group recorded no engagement, so every reader of the store was listed every group's name,
whatever engagement it was made for; any writer could delete one, and file an analysis into one of another
engagement. Now a group records its request's engagement when it is made, over REST and MCP alike; it is listed
only to readers of that engagement (a group has no level, so engagement read access is the whole rule); another
engagement's group is not found, to delete or to file into; and an analysis is filed only into a group of its
own engagement. A group made before groups recorded one is given the sole served engagement when the store
opens, and is otherwise listed only to readers of every engagement served until `assign-engagement` gives it.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_AMBER
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_assurance_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import NOW, account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> Iterator[ServedAccounts]:
    for name in (ENGAGEMENT, OTHER):
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(ENGAGEMENT, None), (OTHER, None)],
    )
    _served.serve_none()


def _reads(served: ServedAccounts, holder: Any, engagement: str) -> None:
    assign_role(served.identity, Grant("account", holder.id, READER, GrantScope(engagement)), actor="test", now=NOW)


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(served: ServedAccounts, login: str) -> set[str]:
    answer = _browser(served, login).get("/api/assurance/groups")
    assert answer.status_code == 200, answer.text
    return {item["group_id"] for item in answer.json()["items"]}


def _over_mcp(served: ServedAccounts, holder: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": tool, "arguments": arguments}, request_id=1, request=request,
    )
    entry = mcp_assurance_server.mcp_assurance_write._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=arguments))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return dict(wire.get("structuredContent") or {})


def _writer(served: ServedAccounts, login: str = "ada") -> Any:
    return cleared(served.identity, account(served.identity, login), TLP_AMBER, writes=True)


def _in_each(store: Any) -> dict[str, str]:
    return {name: store.create_group(f"Filing of {name}", engagement=name) for name in (ENGAGEMENT, OTHER)}


class TestAGroupRecordsItsRequestsEngagement:
    def test_made_over_rest(self, served: ServedAccounts, store: Any) -> None:
        _writer(served)

        made = _browser(served, "ada").post(
            "/api/assurance/groups", json={"name": "Pump safety"}, headers=served.page_headers,
        )

        assert made.status_code == 200, made.text
        assert made.json()["engagement"] == ENGAGEMENT
        assert store.get_group(made.json()["group_id"])["engagement"] == ENGAGEMENT

    def test_made_over_mcp(self, served: ServedAccounts, store: Any) -> None:
        ada = _writer(served)

        made = _over_mcp(served, ada, "assurance_create_group", {"name": "Pump safety"})

        [group] = store.list_groups()
        assert group["engagement"] == ENGAGEMENT, made


class TestAGroupIsListedToItsEngagementsReaders:
    def test_a_reader_of_one_engagement_is_not_listed_anothers_group(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)

        assert _listed(served, "bo") == {groups[ENGAGEMENT]}

    def test_a_reader_of_both_is_listed_both(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        bo = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        _reads(served, bo, OTHER)

        assert _listed(served, "bo") == set(groups.values())

    def test_a_group_with_no_engagement_is_listed_only_to_a_reader_of_every_engagement_served(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        old = store.create_group("Made before groups recorded an engagement")
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        cy = cleared(served.identity, account(served.identity, "cy", role=READER), TLP_AMBER)
        _reads(served, cy, OTHER)

        assert old not in _listed(served, "bo")
        assert old in _listed(served, "cy")


class TestAnotherEngagementsGroupIsNotFound:
    def test_to_delete_over_rest(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        _writer(served)

        refused = _browser(served, "ada").delete(f"/api/assurance/groups/{groups[OTHER]}", headers=served.page_headers)

        assert refused.status_code == 404, refused.text
        assert store.get_group(groups[OTHER]) is not None

    def test_to_delete_over_mcp(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        ada = _writer(served)

        refused = _over_mcp(served, ada, "assurance_delete_group", {"group_id": groups[OTHER]})

        assert refused.get("error", {}).get("code") == "not_found", refused
        assert store.get_group(groups[OTHER]) is not None

    def test_to_file_into(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER, engagement=ENGAGEMENT)
        _writer(served)

        refused = _browser(served, "ada").put(
            f"/api/assurance/analyses/{analysis}/group", json={"group_id": groups[OTHER]}, headers=served.page_headers,
        )

        assert refused.status_code == 404, refused.text
        assert store.get_analysis(analysis)["group_id"] is None

    def test_its_own_engagements_group_is_deleted(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        _writer(served)

        deleted = _browser(served, "ada").delete(
            f"/api/assurance/groups/{groups[ENGAGEMENT]}", headers=served.page_headers,
        )

        assert deleted.status_code == 204, deleted.text
        assert store.get_group(groups[ENGAGEMENT]) is None


class TestAnAnalysisIsFiledOnlyIntoAGroupOfItsEngagement:
    def test_a_writer_of_both_engagements_is_refused_a_group_of_the_other(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        groups = _in_each(store)
        analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER, engagement=ENGAGEMENT)
        _reads(served, _writer(served), OTHER)

        refused = _browser(served, "ada").put(
            f"/api/assurance/analyses/{analysis}/group", json={"group_id": groups[OTHER]}, headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "group_id"
        assert store.get_analysis(analysis)["group_id"] is None

    def test_over_mcp_too(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER, engagement=ENGAGEMENT)
        ada = _writer(served)
        _reads(served, ada, OTHER)

        refused = _over_mcp(
            served, ada, "assurance_file_analysis", {"analysis_id": analysis, "group_id": groups[OTHER]},
        )

        assert refused.get("error", {}).get("code") == "validation_error", refused
        assert store.get_analysis(analysis)["group_id"] is None

    def test_an_analysis_of_another_engagement_is_not_found_over_mcp(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        theirs = store.create_analysis("Theirs", "STPA", tlp=TLP_AMBER, engagement=OTHER)
        ada = _writer(served)

        refused = _over_mcp(served, ada, "assurance_file_analysis", {"analysis_id": theirs, "group_id": groups[OTHER]})

        assert refused.get("error", {}).get("code") == "not_found", refused
        assert store.get_analysis(theirs)["group_id"] is None

    def test_a_group_of_its_own_engagement_is_filed_into(self, served: ServedAccounts, store: Any) -> None:
        groups = _in_each(store)
        analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER, engagement=ENGAGEMENT)
        _writer(served)

        filed = _browser(served, "ada").put(
            f"/api/assurance/analyses/{analysis}/group", json={"group_id": groups[ENGAGEMENT]},
            headers=served.page_headers,
        )

        assert filed.status_code == 200, filed.text
        assert store.get_analysis(analysis)["group_id"] == groups[ENGAGEMENT]


class TestAGroupWithNoEngagementIsGivenOne:
    def test_by_a_system_administrators_assignment_counted_in_its_answer(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        old = store.create_group("Made before groups recorded an engagement")
        kept = store.create_group("Of the other engagement", engagement=OTHER)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)
        browser = _browser(served, "olga")

        planned = browser.post(
            "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT}, headers=served.page_headers,
        ).json()
        assert (planned["groups_assigned"], store.get_group(old)["engagement"]) == (1, None)

        answer = browser.post(
            "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT, "dry_run": False},
            headers=served.page_headers,
        )

        assert answer.status_code == 200, answer.text
        assert answer.json()["groups_assigned"] == 1
        assert "1 group(s)" in answer.json()["message"]
        assert store.get_group(old)["engagement"] == ENGAGEMENT
        assert store.get_group(kept)["engagement"] == OTHER, "a recorded engagement is never moved"


class TestTheUpgradeOnOpen:
    def test_one_engagement_served_gives_it_the_groups_that_record_none(self, tmp_path: Path) -> None:
        from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
        from tests.support.assurance_store_template import provision_store

        db = provision_store(tmp_path / "assurance" / "store.db")
        before = SQLCipherAssuranceStore(db)
        before.unlock()
        old = before.create_group("Made before groups recorded an engagement")
        before.lock()

        several = SQLCipherAssuranceStore(db, sole_engagement=lambda: None)
        several.unlock()
        assert several.get_group(old)["engagement"] is None, "several served: nothing is written"  # type: ignore[index]
        several.lock()

        upgraded = SQLCipherAssuranceStore(db, sole_engagement=lambda: ENGAGEMENT)
        upgraded.unlock()
        assert upgraded.get_group(old)["engagement"] == ENGAGEMENT  # type: ignore[index]
        upgraded.lock()

    def test_a_file_store_gives_them_too(self, tmp_path: Path) -> None:
        from src.infrastructure.assurance._private_git_store import PrivateGitAssuranceStore

        before = PrivateGitAssuranceStore(tmp_path / "git")
        before.unlock()
        old = before.create_group("Made before groups recorded an engagement")
        before.lock()

        upgraded = PrivateGitAssuranceStore(tmp_path / "git", sole_engagement=lambda: ENGAGEMENT)
        upgraded.unlock()

        assert upgraded.get_group(old)["engagement"] == ENGAGEMENT  # type: ignore[index]

    def test_a_store_written_before_groups_recorded_an_engagement_gains_the_column(self, tmp_path: Path) -> None:
        """A schema-7 store's group table has no engagement column; opening it adds one and fills it."""
        from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
        from tests.support.assurance_store_template import provision_store

        db = provision_store(tmp_path / "assurance" / "store.db")
        before = SQLCipherAssuranceStore(db)
        before.unlock()
        conn = before.unlocked_connection()
        conn.execute("ALTER TABLE assurance_groups DROP COLUMN engagement")
        conn.execute(
            "INSERT INTO assurance_groups (group_id, name, description, created_at, updated_at) "
            "VALUES ('GRP@1.aaaa.old', 'Old', '', '2026-01-01', '2026-01-01')",
        )
        conn.commit()
        before.lock()

        upgraded = SQLCipherAssuranceStore(db, sole_engagement=lambda: ENGAGEMENT)
        upgraded.unlock()

        assert upgraded.get_group("GRP@1.aaaa.old")["engagement"] == ENGAGEMENT  # type: ignore[index]
        upgraded.lock()
