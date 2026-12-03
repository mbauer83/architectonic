"""Assurance items are separated by engagement within the one store (7.5).

Analyses, nodes and edges carry the engagement they were made in, taken from the request's engagement. A
read needs clearance at the item's level and read access to its engagement, decided where the one
ceiling is (7.1), over REST and MCP alike. An edge joins items of one engagement, and an architecture
reference is made from the engagement of the item it is for. An item made before engagements were
recorded counts as the served engagement's where exactly one is served; otherwise only a principal who
reads every engagement served reads it, until a system administrator assigns it. A detached engagement's
items are not read.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_AMBER, TLP_GREEN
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
def serving(tmp_path: Path) -> Iterator[list[str]]:
    """The engagements served, in order: both to begin with. A test detaches one by removing it."""
    names = [ENGAGEMENT, OTHER]
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield names
    _served.serve_none()


def _served_by(names: list[str]) -> Callable[[], list[tuple[str, None]]]:
    return lambda: [(name, None) for name in names]


@pytest.fixture()
def served(tmp_path: Path, serving: list[str]) -> ServedAccounts:
    return serving_accounts(tmp_path, transport="https", public_origin=HTTPS, served=_served_by(serving))


def _reads(served: ServedAccounts, holder: Any, engagement: str) -> None:
    assign_role(served.identity, Grant("account", holder.id, READER, GrantScope(engagement)), actor="test", now=NOW)


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(browser: Any) -> set[str]:
    answer = browser.get("/api/assurance/nodes")
    assert answer.status_code == 200, answer.text
    return {item["node_id"] for item in answer.json()["items"]}


def _over_mcp(
    served: ServedAccounts, holder: Any, tool: str = "assurance_list_nodes", arguments: dict[str, Any] | None = None,
    key: str = "node_id",
) -> set[str]:
    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    asked = arguments or {}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": tool, "arguments": asked}, request_id=1,
        request=request,
    )
    entry = mcp_assurance_server.mcp_assurance_read._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=asked))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return {item[key] for item in (wire.get("structuredContent") or {}).get("items", [])}


def _amber_in_each(store: Any) -> dict[str, str]:
    return {
        name: store.create_node("hazard", f"An AMBER hazard of {name}", tlp=TLP_AMBER, engagement=name)
        for name in (ENGAGEMENT, OTHER)
    }


def _made(store: Any, node_type: str, name: str, engagement: str) -> str:
    """A node of `engagement`, in an analysis of it, as the write path makes one."""
    analysis = store.create_analysis(f"Analysis of {name}", "STPA", tlp=TLP_AMBER, engagement=engagement)
    return str(store.create_node(node_type, name, tlp=TLP_AMBER, analysis_id=analysis, engagement=engagement))


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
class TestAReadNeedsTheItemsEngagement:
    def test_a_reader_of_one_engagement_is_not_shown_anothers_node_on_rest_or_mcp(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        nodes = _amber_in_each(store)
        bo = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)

        assert _listed(_browser(served, "bo")) == {nodes[ENGAGEMENT]}
        assert _over_mcp(served, bo) == {nodes[ENGAGEMENT]}
        assert _browser(served, "bo").get(f"/api/assurance/nodes/{nodes[OTHER]}").status_code == 404

    def test_the_batched_record_read_withholds_anothers_node(self, served: ServedAccounts, store: Any) -> None:
        """The node-records read is filtered like the direct read: another engagement's node is not found."""
        nodes = _amber_in_each(store)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)

        answer = _browser(served, "bo").get(
            "/api/assurance/node-records", params={"node_id": [nodes[ENGAGEMENT], nodes[OTHER]]},
        )

        assert answer.status_code == 200, answer.text
        assert [record["node_id"] for record in answer.json()["records"]] == [nodes[ENGAGEMENT]]
        assert answer.json()["not_found"] == [nodes[OTHER]]

    def test_a_reader_of_both_is_shown_both(self, served: ServedAccounts, store: Any) -> None:
        nodes = _amber_in_each(store)
        bo = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        _reads(served, bo, OTHER)

        assert _listed(_browser(served, "bo")) == set(nodes.values())

    def test_a_detached_engagements_node_is_withheld(
        self, served: ServedAccounts, store: Any, serving: list[str],
    ) -> None:
        nodes = _amber_in_each(store)
        bo = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        _reads(served, bo, OTHER)

        serving.remove(OTHER)
        _served.withdraw(OTHER)

        assert _listed(_browser(served, "bo")) == {nodes[ENGAGEMENT]}


class TestAnItemWithNoEngagement:
    def test_counts_as_the_engagement_served_where_one_is(
        self, tmp_path: Path, store: Any, serving: list[str],
    ) -> None:
        serving.remove(OTHER)
        served = serving_accounts(tmp_path, transport="https", public_origin=HTTPS, served=_served_by(serving))
        old = store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)

        assert _listed(_browser(served, "bo")) == {old}

    def test_is_withheld_from_a_reader_of_one_of_several(self, served: ServedAccounts, store: Any) -> None:
        old = store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        cy = cleared(served.identity, account(served.identity, "cy", role=READER), TLP_AMBER)
        _reads(served, cy, OTHER)

        assert old not in _listed(_browser(served, "bo"))
        assert old in _listed(_browser(served, "cy")), "a reader of every engagement served reads it"

    def test_a_system_administrator_assigns_it_and_its_engagements_readers_then_read_it(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        old = store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        kept = store.create_node("hazard", "Already of the other engagement", tlp=TLP_AMBER, engagement=OTHER)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _assigned_by(served, "olga")

        assert answer.json()["assigned"] == 1
        assert store.get_node(old)["engagement"] == ENGAGEMENT
        assert store.get_node(kept)["engagement"] == OTHER, "a recorded engagement is never moved"
        assert _listed(_browser(served, "bo")) == {old}

    def test_the_listings_keep_only_the_items_with_no_engagement_on_rest_and_mcp(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        """What `assign-engagement` would give an engagement is listed, filtered the same over both transports."""
        old_analysis = store.create_analysis("Made before engagements were recorded", "STPA", tlp=TLP_AMBER)
        old_node = store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        _made(store, "hazard", "Recorded with its engagement", ENGAGEMENT)
        cy = cleared(served.identity, account(served.identity, "cy", role=READER), TLP_AMBER)
        _reads(served, cy, OTHER)
        browser = _browser(served, "cy")

        nodes = browser.get("/api/assurance/nodes", params={"unassigned": "true"})
        analyses = browser.get("/api/assurance/analyses", params={"unassigned": "true"})

        assert nodes.status_code == 200, nodes.text
        assert [item["node_id"] for item in nodes.json()["items"]] == [old_node]
        assert nodes.json()["total"] == 1
        assert [item["analysis_id"] for item in analyses.json()["items"]] == [old_analysis]
        assert len(_listed(browser)) == 2, "without the filter every visible node is listed"
        assert _over_mcp(served, cy, "assurance_list_nodes", {"unassigned": True}) == {old_node}
        assert _over_mcp(served, cy, "assurance_list_analyses", {"unassigned": True}, "analysis_id") == {old_analysis}

    def test_the_filter_lists_only_what_the_reader_may_see(self, served: ServedAccounts, store: Any) -> None:
        """A reader of one of several engagements is not shown the unassigned items, filtered or not."""
        store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)

        answer = _browser(served, "bo").get("/api/assurance/nodes", params={"unassigned": "true"})

        assert answer.status_code == 200, answer.text
        assert answer.json()["items"] == []

    def test_an_administrator_limited_to_green_assigns_the_green_item_and_leaves_the_amber_one(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        green = store.create_node("hazard", "A GREEN hazard", tlp=TLP_GREEN)
        amber = store.create_node("hazard", "An AMBER hazard", tlp=TLP_AMBER)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_GREEN)

        answer = _assigned_by(served, "olga").json()

        assert (answer["assigned"], answer["outside_view"]) == (1, 1)
        assert store.get_node(green)["engagement"] == ENGAGEMENT
        assert store.get_node(amber)["engagement"] is None
        assert "AMBER" not in answer["message"] and amber not in answer["message"], "what is outside is not named"

    def test_a_cleared_administrator_assigns_both_and_the_edge_between_them(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        green = store.create_node("hazard", "A GREEN hazard", tlp=TLP_GREEN)
        amber = store.create_node("loss", "An AMBER loss", tlp=TLP_AMBER)
        store.add_edge(green, amber, "leads-to")
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _assigned_by(served, "olga").json()

        assert (answer["assigned"], answer["edges_assigned"], answer["outside_view"]) == (2, 1, 0)
        assert {store.get_node(node)["engagement"] for node in (green, amber)} == {ENGAGEMENT}
        assert [edge["engagement"] for edge in store.list_edges()] == [ENGAGEMENT]

    def test_an_edge_to_an_item_outside_view_stays_unassigned(self, served: ServedAccounts, store: Any) -> None:
        green = store.create_node("hazard", "A GREEN hazard", tlp=TLP_GREEN)
        amber = store.create_node("loss", "An AMBER loss", tlp=TLP_AMBER)
        store.add_edge(green, amber, "leads-to")
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_GREEN)

        answer = _assigned_by(served, "olga").json()

        assert (answer["assigned"], answer["edges_assigned"]) == (1, 0)
        assert [edge["engagement"] for edge in store.list_edges()] == [None]

    def test_with_nothing_within_view_it_says_so_rather_than_refusing(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        amber = store.create_node("hazard", "An AMBER hazard", tlp=TLP_AMBER)
        account(served.identity, "olga", administrator=True, role=None)

        answer = _assigned_by(served, "olga").json()

        assert (answer["assigned"], answer["outside_view"]) == (0, 1)
        assert answer["message"].startswith("No unassigned record is within your view")
        assert store.get_node(amber)["engagement"] is None

    def test_only_a_system_administrator_assigns(self, served: ServedAccounts, store: Any) -> None:
        old = store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        cleared(served.identity, account(served.identity, "bo"), TLP_AMBER, writes=True)

        answer = _browser(served, "bo").post(
            "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT, "dry_run": False},
            headers=served.page_headers,
        )

        assert answer.status_code == 403, answer.text
        assert store.get_node(old)["engagement"] is None

    def test_an_engagement_not_served_is_refused(self, served: ServedAccounts, store: Any) -> None:
        store.create_node("hazard", "Made before engagements were recorded", tlp=TLP_AMBER)
        account(served.identity, "olga", administrator=True, role=None)

        answer = _browser(served, "olga").post(
            "/api/assurance/assign-engagement", json={"engagement": "ENG-GONE", "dry_run": False},
            headers=served.page_headers,
        )

        assert answer.status_code == 422, answer.text


def _assigned_by(served: ServedAccounts, login: str) -> Any:
    answer = _browser(served, login).post(
        "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT, "dry_run": False},
        headers=served.page_headers,
    )
    assert answer.status_code == 200, answer.text
    return answer


class TestAWriteIsKeptToOneEngagement:
    def test_a_node_records_the_engagement_its_request_addressed(self, served: ServedAccounts, store: Any) -> None:
        cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
        analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER, engagement=ENGAGEMENT)

        made = _browser(served, "ada").post(
            f"/api/assurance/analyses/{analysis}/nodes",
            json={"node_type": "hazard", "name": "Made here", "tlp": TLP_AMBER}, headers=served.page_headers,
        )

        assert made.status_code == 200, made.text
        assert store.get_node(made.json()["node_id"])["engagement"] == ENGAGEMENT

    def test_an_edge_between_engagements_is_refused(self, served: ServedAccounts, store: Any) -> None:
        here = _made(store, "hazard", "A hazard here", ENGAGEMENT)
        there = _made(store, "loss", "A loss elsewhere", OTHER)
        ada = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
        _reads(served, ada, OTHER)

        refused = _browser(served, "ada").post(
            "/api/assurance/edges", json={"source_id": here, "target_id": there, "conn_type": "leads-to"},
            headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert store.list_edges() == []

    def test_an_edge_within_the_engagement_records_it(self, served: ServedAccounts, store: Any) -> None:
        hazard = _made(store, "hazard", "A hazard here", ENGAGEMENT)
        loss = _made(store, "loss", "A loss here", ENGAGEMENT)
        cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

        made = _browser(served, "ada").post(
            "/api/assurance/edges", json={"source_id": hazard, "target_id": loss, "conn_type": "leads-to"},
            headers=served.page_headers,
        )

        assert made.status_code == 200, made.text
        [edge] = store.list_edges()
        assert edge["engagement"] == ENGAGEMENT

    def test_an_architecture_reference_from_another_engagement_is_refused(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        there = _made(store, "hazard", "A hazard elsewhere", OTHER)
        ada = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
        _reads(served, ada, OTHER)

        refused = _browser(served, "ada").post(
            "/api/assurance/arch-refs",
            json={"assurance_node_id": there, "arch_artifact_id": "APP@1.abcdef.pump", "ref_type": "analyses"},
            headers=served.page_headers,
        )

        assert refused.status_code == 422, refused.text
        assert store.list_arch_refs(assurance_node_id=there) == []


def test_the_local_user_joins_an_item_with_no_engagement_to_one_made_now() -> None:
    """Single-user work reads every item; one made before engagements were recorded counts as the engagement
    addressed, so an edge from it to a node made now is not refused (the MCP write walk found this)."""
    from src.application.access.clearance import EngagementReach, reach
    from src.application.assurance.reader_reach import reaching_with
    from src.application.assurance.write_clearance import edge_engagement

    local = reach(
        deployment_ceiling="TLP:RED", clearance="TLP:RED", transport_cap=None,
        engagements=EngagementReach.unrestricted(ENGAGEMENT),
    )
    with reaching_with(lambda: local):
        assert edge_engagement({"engagement": None}, {"engagement": ENGAGEMENT}) == (True, ENGAGEMENT)
        assert edge_engagement({"engagement": OTHER}, {"engagement": ENGAGEMENT})[0] is False
