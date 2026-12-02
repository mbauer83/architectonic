"""Security records are separated by engagement within the one store, as analyses, nodes and edges are (Q3, A).

Old behaviour: the six signal tables carried no engagement, and the exposure policy read "a record without an
engagement field" as everyone's, so a reader cleared to TLP:AMBER in engagement X read engagement Y's SBOM
components, vulnerability findings and VEX assessments on REST and MCP, and could ingest over Y's snapshot or
assess it.

Now a snapshot records the engagement it was ingested in, its components and findings are read through it,
and a VEX assessment records its own. A read needs clearance at the record's level and read access to its
engagement, decided by the one exposure policy. Writes into another engagement's snapshot chain, assessments
of it and deletions of it are refused. The canonical vulnerability identities stay shared.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.clearance import EngagementReach, reach
from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.assurance.reader_reach import reaching_with
from src.application.identity.roles import assign_role
from src.application.security_signals.command import (
    IngestActivated,
    IngestBundle,
    IngestInvalid,
    ingest_security_signals,
)
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.domain.assurance.security_signal_snapshot import AnchorDescriptor
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.assurance import served_engagement_upgrade
from src.infrastructure.assurance._snapshot_store import SQLCipherSnapshotStore
from src.infrastructure.assurance._vex_assessment_store import SQLCipherVexAssessmentStore
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_assurance_server
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import provision_store
from tests.support.identity_fixtures import NOW, account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"
ANCHOR = {ENGAGEMENT: "APP@1.aaaaaa", OTHER: "APP@2.bbbbbb"}
VULNERABILITY = "CVE-2026-4242"


def _opened(db: Path) -> Any:
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore

    store = SQLCipherAssuranceStore(db, sole_engagement=served_engagement_upgrade.sole_served_engagement)
    store.unlock()
    return store


@pytest.fixture()
def serving(tmp_path: Path) -> Iterator[list[str]]:
    names = [ENGAGEMENT, OTHER]
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield names
    _served.serve_none()


@pytest.fixture()
def stores(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, serving: list[str]) -> Iterator[SimpleNamespace]:
    store = _opened(provision_store(tmp_path / "assurance" / "store.db"))
    signals = SimpleNamespace(
        store=store, archive=SimpleNamespace(append=lambda *_a, **_k: None),
        snapshot_store=SQLCipherSnapshotStore(store._thread_conn_or_none),  # noqa: SLF001
        vex_store=SQLCipherVexAssessmentStore(store._thread_conn_or_none),  # noqa: SLF001
        store_backend="sqlcipher", signals_backend="sqlcipher-colocated", archive_backend="standard",
    )
    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: signals)
    monkeypatch.setattr(AssuranceContext, "max_classification", property(lambda _self: TLP_RED))
    yield signals
    store.lock()


@pytest.fixture()
def served(tmp_path: Path, serving: list[str]) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(name, None) for name in serving],
    )


def _ingested(snapshots: Any, engagement: str | None, *, anchor: str | None = None, snapshot: str = "") -> str:
    """An active snapshot of `engagement` for its anchor, with one component, one finding and one VEX."""
    anchor = anchor or ANCHOR[engagement or ENGAGEMENT]
    snapshot_id = snapshot or f"SNAP@{engagement or 'none'}"
    snapshots.create_staging_snapshot(
        snapshot_id=snapshot_id, anchor_entity_id=anchor, request_id=f"r-{snapshot_id}",
        request_payload_digest=f"d-{snapshot_id}", engagement=engagement,
    )
    snapshots.populate_snapshot(
        snapshot_id,
        components=[{"component_id": "C1", "name": f"lib-of-{engagement}", "purl": f"pkg:pypi/lib-{engagement}@1",
                     "tlp": TLP_AMBER}],
        findings=[{"component_id": "C1", "external_ids": [VULNERABILITY], "tlp": TLP_AMBER}],
    )
    snapshots.complete_snapshot(snapshot_id)
    snapshots.activate_snapshot(snapshot_id)
    return snapshot_id


def _assessed(vex: Any, engagement: str | None) -> None:
    vex.record_vex_assessment(
        anchor_entity_id=ANCHOR[engagement or ENGAGEMENT], canonical_component_id=f"pkg:pypi/lib-{engagement}@1",
        canonical_vulnerability_id=VULNERABILITY, vex_status="under_investigation", justification="",
        author="analyst", engagement=engagement,
    )


def _reader_of_here(served: ServedAccounts) -> Any:
    return cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)


def _writer_of_here(served: ServedAccounts) -> Any:
    return cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _items(answer: Any) -> list[dict[str, Any]]:
    assert answer.status_code == 200, answer.text
    return list(answer.json()["items"])


def _tool(served: ServedAccounts, holder: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": name, "arguments": arguments}, request_id=1, request=request,
    )
    entry = mcp_assurance_server.mcp_assurance_read._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=name, arguments=arguments))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return dict(wire.get("structuredContent") or {})


class TestAReadNeedsTheRecordsEngagement:
    def test_another_engagements_components_findings_and_posture_are_not_shown_on_rest(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        for engagement in (ENGAGEMENT, OTHER):
            _ingested(stores.snapshot_store, engagement)
        _reader_of_here(served)
        bo = _browser(served, "bo")
        here, there = ANCHOR[ENGAGEMENT], ANCHOR[OTHER]

        assert [c["name"] for c in _items(bo.get(f"/api/assurance/arch-artifacts/{here}/security-components"))] == [
            f"lib-of-{ENGAGEMENT}"]
        hidden = bo.get(f"/api/assurance/arch-artifacts/{there}/security-components").json()
        assert hidden["items"] == [] and hidden["withheld"] == 0, "not even how many another engagement holds"
        assert _items(bo.get(f"/api/assurance/arch-artifacts/{there}/security-findings")) == []
        assert len(_items(bo.get(f"/api/assurance/arch-artifacts/{here}/security-findings"))) == 1
        assert bo.get(f"/api/assurance/arch-artifacts/{there}/security-metrics").json()["content_state"] == (
            "no_active_snapshot")
        theirs = stores.snapshot_store.list_snapshot_components(f"SNAP@{OTHER}")[0]["component_id"]
        assert bo.get(f"/api/assurance/security-components/{theirs}").status_code == 404
        stats = bo.get("/api/assurance/security-stats").json()
        assert [entity["entity_id"] for entity in stats["assessed_entities"]] == [here]
        impact = bo.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        assert [entity["anchor_entity_id"] for entity in impact["affected"]] == [here]

    def test_another_engagements_vex_is_not_shown(self, served: ServedAccounts, stores: SimpleNamespace) -> None:
        for engagement in (ENGAGEMENT, OTHER):
            _ingested(stores.snapshot_store, engagement)
            _assessed(stores.vex_store, engagement)
        _reader_of_here(served)
        bo = _browser(served, "bo")

        def revisions(engagement: str) -> list[dict[str, Any]]:
            return _items(bo.get(
                f"/api/assurance/arch-artifacts/{ANCHOR[engagement]}/vex-assessments",
                params={"canonical_component_id": f"pkg:pypi/lib-{engagement}@1",
                        "canonical_vulnerability_id": VULNERABILITY},
            ))

        assert len(revisions(ENGAGEMENT)) == 1
        assert revisions(OTHER) == []

    def test_mcp_answers_as_rest_does(self, served: ServedAccounts, stores: SimpleNamespace) -> None:
        for engagement in (ENGAGEMENT, OTHER):
            _ingested(stores.snapshot_store, engagement)
        bo = _reader_of_here(served)

        components = _tool(served, bo, "assurance_list_bom_components", {"anchor_entity_id": ANCHOR[OTHER]})
        findings = _tool(served, bo, "assurance_list_vulnerabilities", {})
        stats = _tool(served, bo, "assurance_security_stats", {})

        assert components["items"] == [] and components["withheld"] == 0
        assert {finding["assessed_entity_id"] for finding in findings["items"]} == {ANCHOR[ENGAGEMENT]}
        assert [entity["entity_id"] for entity in stats["assessed_entities"]] == [ANCHOR[ENGAGEMENT]]

    def test_a_reader_of_both_engagements_is_shown_both(self, served: ServedAccounts, stores: SimpleNamespace) -> None:
        for engagement in (ENGAGEMENT, OTHER):
            _ingested(stores.snapshot_store, engagement)
        bo = _reader_of_here(served)
        assign_role(served.identity, Grant("account", bo.id, READER, GrantScope(OTHER)), actor="test", now=NOW)

        stats = _browser(served, "bo").get("/api/assurance/security-stats").json()

        assert {entity["entity_id"] for entity in stats["assessed_entities"]} == set(ANCHOR.values())


class TestAWriteIsKeptToOneEngagement:
    @staticmethod
    def _as_a_writer_of_here(act: Callable[[], Any]) -> Any:
        writer = reach(
            deployment_ceiling=TLP_RED, clearance=TLP_RED, transport_cap=None,
            engagements=EngagementReach(ENGAGEMENT, frozenset({ENGAGEMENT, OTHER}), (ENGAGEMENT, OTHER)),
        )
        with reaching_with(lambda: writer):
            return act()

    @staticmethod
    def _bundle(anchor: str, request_id: str) -> IngestBundle:
        return IngestBundle(
            anchor_entity_id=anchor, request_id=request_id,
            components=({"component_id": "C1", "name": "lib"},), findings=(),
        )

    @staticmethod
    def _ingest(stores: SimpleNamespace, bundle: IngestBundle) -> Any:
        known = SimpleNamespace(describe_anchor=lambda entity_id: AnchorDescriptor(entity_id, "application-component"))
        return ingest_security_signals(
            bundle, store=stores.snapshot_store, new_snapshot_id=lambda: f"SNAP@{bundle.request_id}",
            anchor_reader=known,
        )

    def test_an_ingest_records_the_engagement_its_request_addressed(self, stores: SimpleNamespace) -> None:
        made = self._as_a_writer_of_here(lambda: self._ingest(stores, self._bundle(ANCHOR[ENGAGEMENT], "fresh")))

        assert isinstance(made, IngestActivated), made
        assert stores.snapshot_store.get_snapshot(made.snapshot_id)["engagement"] == ENGAGEMENT

    def test_an_ingest_over_another_engagements_snapshot_is_refused(self, stores: SimpleNamespace) -> None:
        theirs = _ingested(stores.snapshot_store, OTHER)

        refused = self._as_a_writer_of_here(lambda: self._ingest(stores, self._bundle(ANCHOR[OTHER], "over")))

        assert isinstance(refused, IngestInvalid)
        assert [error.field for error in refused.errors] == ["anchor_entity_id"]
        assert stores.snapshot_store.get_active_snapshot(ANCHOR[OTHER])["snapshot_id"] == theirs

    def test_assessing_another_engagements_snapshot_is_refused(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        _ingested(stores.snapshot_store, OTHER)
        _writer_of_here(served)

        refused = _browser(served, "ada").post(
            f"/api/assurance/arch-artifacts/{ANCHOR[OTHER]}/vex-assessments", headers=served.page_headers,
            json={"canonical_component_id": f"pkg:pypi/lib-{OTHER}@1", "canonical_vulnerability_id": VULNERABILITY,
                  "vex_status": "under_investigation"},
        )

        assert refused.status_code == 422, refused.text
        assert stores.vex_store.list_anchor_assessments(ANCHOR[OTHER]) == []

    def test_an_assessment_records_the_engagement_its_request_addressed(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        _ingested(stores.snapshot_store, ENGAGEMENT)
        _writer_of_here(served)

        made = _browser(served, "ada").post(
            f"/api/assurance/arch-artifacts/{ANCHOR[ENGAGEMENT]}/vex-assessments", headers=served.page_headers,
            json={"canonical_component_id": f"pkg:pypi/lib-{ENGAGEMENT}@1",
                  "canonical_vulnerability_id": VULNERABILITY, "vex_status": "under_investigation"},
        )

        assert made.status_code == 200, made.text
        [revision] = stores.vex_store.list_anchor_assessments(ANCHOR[ENGAGEMENT])
        assert revision["engagement"] == ENGAGEMENT

    def test_deleting_another_engagements_snapshot_is_not_found(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        theirs = _ingested(stores.snapshot_store, OTHER)
        _writer_of_here(served)
        ada = _browser(served, "ada")

        one = ada.delete(f"/api/assurance/security-snapshots/{theirs}", headers=served.page_headers)
        every = ada.delete(
            f"/api/assurance/arch-artifacts/{ANCHOR[OTHER]}/security-snapshots", headers=served.page_headers,
        )

        assert one.status_code == 404, one.text
        assert every.status_code == 404, every.text
        assert stores.snapshot_store.get_snapshot(theirs) is not None


class TestTheUpgrade:
    def test_one_engagement_served_gives_it_the_snapshots_and_assessments_that_record_none(
        self, tmp_path: Path,
    ) -> None:
        db = provision_store(tmp_path / "assurance" / "store.db")
        _served.serve_none()
        store = _opened(db)
        snapshots = SQLCipherSnapshotStore(store._thread_conn_or_none)  # noqa: SLF001
        vex = SQLCipherVexAssessmentStore(store._thread_conn_or_none)  # noqa: SLF001
        old = _ingested(snapshots, None)
        _assessed(vex, None)
        store.lock()
        _served.serve(_served.ServedEngagement(ENGAGEMENT, None, tmp_path / ENGAGEMENT))  # type: ignore[arg-type]
        try:
            store = _opened(db)
            snapshots = SQLCipherSnapshotStore(store._thread_conn_or_none)  # noqa: SLF001
            vex = SQLCipherVexAssessmentStore(store._thread_conn_or_none)  # noqa: SLF001

            assert snapshots.get_snapshot(old)["engagement"] == ENGAGEMENT
            assert [row["engagement"] for row in vex.list_anchor_assessments(ANCHOR[ENGAGEMENT])] == [ENGAGEMENT]
            store.lock()
        finally:
            _served.serve_none()


def _assign(served: ServedAccounts, *, dry_run: bool = False) -> dict[str, Any]:
    answer = _browser(served, "olga").post(
        "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT, "dry_run": dry_run},
        headers=served.page_headers,
    )
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _classified(stores: SimpleNamespace, snapshot_id: str, tlp: str) -> None:
    """A snapshot ingested at another level than the default; no write path sets one after ingest."""
    connection = stores.store._thread_conn_or_none()  # noqa: SLF001
    connection.execute("UPDATE security_signal_snapshots SET tlp = ? WHERE snapshot_id = ?", (tlp, snapshot_id))
    connection.commit()


class TestAnAdministratorAssignsTheSecurityRecordsWithNone:
    """With several engagements served, nothing gives a snapshot or a VEX assessment that records no engagement
    to one except a system administrator's assignment, the same act that gives analyses, nodes and edges."""

    def test_the_snapshots_and_assessments_within_view_are_given_and_their_engagements_readers_read_them(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        old = _ingested(stores.snapshot_store, None)
        _assessed(stores.vex_store, None)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)
        _reader_of_here(served)

        answer = _assign(served)

        assert (answer["snapshots_assigned"], answer["assessments_assigned"], answer["outside_view"]) == (1, 1, 0)
        assert stores.snapshot_store.get_snapshot(old)["engagement"] == ENGAGEMENT
        assert [row["engagement"] for row in stores.vex_store.list_anchor_assessments(ANCHOR[ENGAGEMENT])] == [
            ENGAGEMENT]
        bo, here = _browser(served, "bo"), ANCHOR[ENGAGEMENT]
        assert [c["name"] for c in _items(bo.get(f"/api/assurance/arch-artifacts/{here}/security-components"))] == [
            "lib-of-None"], "the snapshot's components follow it"
        assert len(_items(bo.get(f"/api/assurance/arch-artifacts/{here}/security-findings"))) == 1

    def test_a_snapshot_above_the_administrators_view_is_left_and_counted_not_named(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        red = _ingested(stores.snapshot_store, None)
        _classified(stores, red, TLP_RED)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _assign(served)

        assert (answer["snapshots_assigned"], answer["outside_view"]) == (0, 1)
        assert stores.snapshot_store.get_snapshot(red)["engagement"] is None
        assert red not in answer["message"]

    def test_a_dry_run_counts_what_would_be_given_and_writes_nothing(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        old = _ingested(stores.snapshot_store, None)
        _assessed(stores.vex_store, None)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _assign(served, dry_run=True)

        assert (answer["snapshots_assigned"], answer["assessments_assigned"], answer["dry_run"]) == (1, 1, True)
        assert "would be given" in answer["message"]
        assert stores.snapshot_store.get_snapshot(old)["engagement"] is None
        assert stores.vex_store.list_unassigned_assessments() != []

    def test_a_request_that_does_not_say_dry_run_writes_nothing(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        old = _ingested(stores.snapshot_store, None)
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _browser(served, "olga").post(
            "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT}, headers=served.page_headers,
        )

        assert answer.status_code == 200, answer.text
        assert answer.json()["dry_run"] is True
        assert stores.snapshot_store.get_snapshot(old)["engagement"] is None
