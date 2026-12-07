"""The assurance store is read within the reader's clearance, over REST and MCP alike (7.1, SC15).

A principal's clearance is a role on the deployment (`clearance-green`, `-amber`, `-red`), held directly or
through a group; nothing else reaches the store. Every assurance read is filtered by one ceiling — the
lowest of the deployment's, the clearance and the transport's — built where the request was admitted:

* a reader cleared below a node's level is not shown it, in a listing or by its id;
* a principal with no clearance is refused the store's operations, and the confidential-diagram viewer
  refuses them a diagram above their ceiling even while the store is unlocked;
* a writer cannot give a record a level above their clearance;
* an MCP tool answers within the same ceiling as the REST route.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import READER, clearance_role
from src.application.access.grants import Grant
from src.application.identity.accounts import add_member, create_group
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_AMBER, TLP_AMBER_STRICT, TLP_GREEN, TLP_RED
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_assurance_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers.diagrams import _serving
from src.infrastructure.rest.routers.viewpoints._freshness import fresh_viewpoints_runtime_catalogs_dependency
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import NOW, account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
_CONTROL_STRUCTURE = "CSD@1.aaaaaa.amber-control-structure"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """A scratch store, unlocked, as the store every assurance read of this process opens."""
    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path, transport="https", public_origin=HTTPS)


def _nodes(store: Any) -> dict[str, str]:
    return {
        level: store.create_node("hazard", f"A {level} hazard", tlp=level) for level in (TLP_GREEN, TLP_AMBER, TLP_RED)
    }


def _analysis(store: Any) -> str:
    return str(store.create_analysis("Pump", "STPA", tlp=TLP_GREEN))


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(browser: Any) -> set[str]:
    answer = browser.get("/api/assurance/nodes")
    assert answer.status_code == 200, answer.text
    return {item["node_id"] for item in answer.json()["items"]}


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
class TestAReadIsFilteredByClearance:
    def test_an_under_cleared_reader_is_shown_nothing_above_their_clearance(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        nodes = _nodes(store)
        cleared(served.identity, account(served.identity, "ada"), TLP_GREEN)
        cleared(served.identity, account(served.identity, "bo"), TLP_AMBER)

        assert _listed(_browser(served, "ada")) == {nodes[TLP_GREEN]}
        assert _listed(_browser(served, "bo")) == {nodes[TLP_GREEN], nodes[TLP_AMBER]}

    def test_a_node_above_the_clearance_is_not_found_by_its_id(self, served: ServedAccounts, store: Any) -> None:
        nodes = _nodes(store)
        cleared(served.identity, account(served.identity, "ada"), TLP_GREEN)
        ada = _browser(served, "ada")

        assert ada.get(f"/api/assurance/nodes/{nodes[TLP_GREEN]}").status_code == 200
        assert ada.get(f"/api/assurance/nodes/{nodes[TLP_AMBER]}").status_code == 404

    def test_a_clearance_held_through_a_group_is_the_members(self, served: ServedAccounts, store: Any) -> None:
        nodes = _nodes(store)
        ada = account(served.identity, "ada")
        team = create_group(served.identity, name="assurance", scope="deployment")
        add_member(served.identity, team.id, ada.id, now=NOW)
        grant = Grant("group", team.id, clearance_role(TLP_AMBER), GrantScope())
        assign_role(served.identity, grant, actor="test", now=NOW)

        assert _listed(_browser(served, "ada")) == {nodes[TLP_GREEN], nodes[TLP_AMBER]}

    def test_a_deployment_reader_without_clearance_is_refused_the_store(
        self, served: ServedAccounts, store: Any,
    ) -> None:
        _nodes(store)
        cy = account(served.identity, "cy", role=None)
        assign_role(served.identity, Grant("account", cy.id, READER, GrantScope()), actor="test", now=NOW)

        answer = _browser(served, "cy").get("/api/assurance/nodes")

        assert answer.status_code == 403, answer.text

    def test_a_system_administrator_is_cleared_only_by_a_grant(self, served: ServedAccounts, store: Any) -> None:
        _nodes(store)
        account(served.identity, "olga", administrator=True, role=None)

        assert _browser(served, "olga").get("/api/assurance/nodes").status_code == 403

    def test_a_refusal_for_want_of_a_clearance_says_so(self, served: ServedAccounts, store: Any) -> None:
        """An administrator with no clearance is told that a clearance is what is missing (B176.2): the
        Assurance store page shows the server's reason, and has no other way to know it."""
        _analysis(store)
        account(served.identity, "olga", administrator=True, role=None)

        answer = _browser(served, "olga").get("/api/assurance/analyses", params={"unassigned": True})

        assert answer.status_code == 403, answer.text
        detail = answer.json()["detail"]
        assert detail["details"]["reason_code"] == "no_clearance"
        assert "clearance" in detail["message"]


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
class TestTheConfidentialDiagramViewer:
    """Acceptance 7.1: with the store unlocked, a user without clearance gets 403 on an AMBER control
    structure's SVG."""

    @pytest.fixture()
    def amber_diagram(self, served: ServedAccounts, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        source = tmp_path / f"{_CONTROL_STRUCTURE}.puml"
        source.write_text(
            f"---\nartifact-id: {_CONTROL_STRUCTURE}\nartifact-type: diagram\nname: Pump control\n"
            "diagram-type: control-structure\ntlp: TLP:AMBER\nversion: 0.1.0\nstatus: draft\n"
            "last-updated: '2026-06-16'\n---\n@startuml\n@enduml\n",
            encoding="utf-8",
        )
        record = SimpleNamespace(artifact_id=_CONTROL_STRUCTURE, diagram_type="control-structure", path=source)
        repo = SimpleNamespace(get_diagram=lambda _id: record)
        monkeypatch.setattr(_serving.s, "maybe_engagement_root", lambda: tmp_path)
        monkeypatch.setattr(_serving.s, "get_repo", lambda: repo)
        # The catalogs are read only to render, which a refused request never reaches.
        served.app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: None
        return source

    @pytest.mark.parametrize("level", [None, TLP_GREEN], ids=["without clearance", "cleared for green"])
    def test_a_reader_not_cleared_for_it_gets_403_while_the_store_is_unlocked(
        self, served: ServedAccounts, store: Any, amber_diagram: Path, level: str | None,
    ) -> None:
        ada = account(served.identity, "ada")
        if level is not None:
            cleared(served.identity, ada, level)
        assert store.is_unlocked()

        answer = _browser(served, "ada").get(f"/api/diagrams/{_CONTROL_STRUCTURE}/svg")

        assert answer.status_code == 403, answer.text


    def test_over_plain_http_a_reader_cleared_for_amber_gets_403_at_the_transport_cap(
        self, tmp_path: Path, store: Any, amber_diagram: Path,
    ) -> None:
        """SC15 with SC16: the viewer applies the transport's cap too, not only the reader's clearance."""
        over_http = serving_accounts(tmp_path / "over-http")
        over_http.app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: None
        cleared(over_http.identity, account(over_http.identity, "ada"), TLP_AMBER)
        assert store.is_unlocked()

        answer = _browser(over_http, "ada").get(f"/api/diagrams/{_CONTROL_STRUCTURE}/svg")

        assert answer.status_code == 403, answer.text


class TestAWriteIsHeldToTheWritersClearance:
    def test_a_writer_cannot_classify_a_node_above_their_clearance(self, served: ServedAccounts, store: Any) -> None:
        cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
        ada, analysis = _browser(served, "ada"), _analysis(store)

        def create(tlp: str) -> Any:
            body = {"node_type": "hazard", "name": f"Raised at {tlp}", "tlp": tlp}
            return ada.post(f"/api/assurance/analyses/{analysis}/nodes", json=body, headers=served.page_headers)

        assert create(TLP_AMBER).status_code == 200
        refused = create(TLP_RED)
        assert refused.status_code == 422, refused.text
        assert refused.json()["detail"]["code"] == "validation_error"
        assert all(node["tlp"] != TLP_RED for node in store.list_nodes())

    def test_a_node_above_the_writers_clearance_is_not_there_to_edit(self, served: ServedAccounts, store: Any) -> None:
        red = store.create_node("hazard", "Kept above", tlp=TLP_RED)
        cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

        answer = _browser(served, "ada").patch(
            f"/api/assurance/nodes/{red}", json={"name": "Renamed"}, headers=served.page_headers,
        )

        assert answer.status_code == 404
        assert store.get_node(red)["name"] == "Kept above"

    def test_clearance_alone_does_not_write(self, served: ServedAccounts, store: Any) -> None:
        cleared(served.identity, account(served.identity, "ada"), TLP_RED)

        answer = _browser(served, "ada").post(
            f"/api/assurance/analyses/{_analysis(store)}/nodes",
            json={"node_type": "hazard", "name": "x", "tlp": TLP_GREEN}, headers=served.page_headers,
        )

        assert answer.status_code == 403
        # Cleared, so what is missing is a writer's role, and the refusal does not name a clearance.
        assert answer.json()["detail"]["details"]["reason_code"] == "not_permitted"


def _tool_listing(served: ServedAccounts, principal: Principal) -> set[str]:
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    params = {"name": "assurance_list_nodes", "arguments": {}}
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params=params, request_id=1, request=request,
    )
    server = mcp_assurance_server.mcp_assurance_read._lowlevel_server  # noqa: SLF001
    entry = server.get_request_handler("tools/call")

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name="assurance_list_nodes", arguments={}))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    structured = wire.get("structuredContent") or {}
    return {item["node_id"] for item in structured.get("items", [])}


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
def test_an_mcp_read_answers_within_the_same_ceiling_as_rest(served: ServedAccounts, store: Any) -> None:
    nodes = _nodes(store)
    ada = cleared(served.identity, account(served.identity, "ada"), TLP_GREEN)
    principal = Principal(ada.id, SessionCredential("ses_mcp"))

    over_mcp = _tool_listing(served, principal)

    assert over_mcp == _listed(_browser(served, "ada")) == {nodes[TLP_GREEN]}


def test_unlocking_belongs_to_system_administrators(served: ServedAccounts, store: Any) -> None:
    """Acceptance 7.2: unlock by a session that is not a system administrator's is refused — whatever
    clearance or assurance role it holds."""
    cleared(served.identity, account(served.identity, "ada"), TLP_RED, writes=True)
    account(served.identity, "olga", administrator=True, role=None)
    body: dict[str, object] = {}  # a reload alone: authorizing the process would outlive the test

    refused = _browser(served, "ada").post("/api/assurance/reload", json=body, headers=served.page_headers)
    admitted = _browser(served, "olga").post("/api/assurance/reload", json=body, headers=served.page_headers)

    assert refused.status_code == 403, refused.text
    assert admitted.status_code != 403, admitted.text


def test_a_clearance_for_amber_strict_reads_it_and_one_for_amber_does_not(served: ServedAccounts, store: Any) -> None:
    """TLP 2.0: AMBER+STRICT lies between AMBER and RED, and its clearance role is generated with the others."""
    strict = store.create_node("hazard", "A strict hazard", tlp=TLP_AMBER_STRICT)
    red = store.create_node("hazard", "A red hazard", tlp=TLP_RED)
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER)
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER_STRICT)

    assert clearance_role(TLP_AMBER_STRICT) == "clearance-amber-strict"
    assert strict not in _listed(_browser(served, "ada"))
    assert _listed(_browser(served, "bo")) >= {strict} and red not in _listed(_browser(served, "bo"))
