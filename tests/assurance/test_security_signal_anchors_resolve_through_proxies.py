"""A security-signal anchor named by a promoted element's proxy id is the element itself.

Old behaviour: promotion leaves the engagement a `global-artifact-reference` proxy with an id of its own. The
signal surfaces took an anchor id as given, so an ingest by the proxy id was checked against the proxy record
(an internal type no SBOM can describe) and refused, while every per-anchor read, VEX write and deletion by the
proxy id looked under a key nothing was stored under: an empty posture, no components, nothing to delete.

Now every per-anchor surface — ingest (REST and MCP), components, findings and metrics (REST and MCP), VEX (REST),
deletion by anchor (REST and MCP) and the viewpoint signal attributes — reads a proxy id as the enterprise element
it stands for (`AnchorReader`), so an ingest by the proxy id keys the same snapshot, components, impact and VEX as
one by the original id.

Every store and repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from mcp.server.mcpserver import MCPServer
from starlette.testclient import TestClient

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.assurance.anchor_reader import anchor_reader_for
from src.infrastructure.rest.routers import _served, state
from tests.support.api_app import build_api_app

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

ORIGINAL = "APP@1000000501.SigTgt.billing-service"
PROXY = "GAR@1000000502.SigPrx.billing-service"
ORIGINAL_KEY = "APP@1000000501.SigTgt"
VULNERABILITY = "OSV-URLLIB"

_BOM: dict[str, Any] = {
    "bomFormat": "CycloneDX",
    "serialNumber": "urn:uuid:proxy",
    "version": 1,
    "metadata": {"component": {"bom-ref": "root", "name": "app", "version": "1.0"}},
    "components": [
        {"bom-ref": "urllib3", "name": "urllib3", "version": "1.26.0", "purl": "pkg:pypi/urllib3@1.26.0"},
    ],
    "dependencies": [{"ref": "root", "dependsOn": ["urllib3"]}],
}

_ADVISORY: dict[str, Any] = {
    "id": VULNERABILITY,
    "affected": [{
        "package": {"purl": "pkg:pypi/urllib3"},
        "ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.26.5"}]}],
    }],
}


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _original_md() -> str:
    return (
        f"---\nartifact-id: {ORIGINAL}\nartifact-type: application-component\nname: Billing Service\n"
        "version: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n"
        "## Billing Service\n"
    )


def _proxy_md() -> str:
    return (
        f"---\nartifact-id: {PROXY}\nartifact-type: global-artifact-reference\nname: Billing Service\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\nglobal-artifact-id: {ORIGINAL}\n"
        "global-artifact-type: entity\nglobal-artifact-entity-type: application-component\n---\n\n"
        f"<!-- §content -->\n\n## Billing Service\n\nEngagement-repo proxy for promoted entity `{ORIGINAL}`.\n"
    )


@pytest.fixture()
def served_model(tmp_path: Path) -> Iterator[None]:
    """An engagement holding the proxy of an application component promoted to the enterprise, served."""
    engagement = tmp_path / "engagements" / "ENG-SIG" / "architecture-repository"
    enterprise = tmp_path / "enterprise-repository"
    _write(enterprise / "model/application/application-component" / f"{ORIGINAL}.md", _original_md())
    _write(engagement / "model/common/global-artifact-reference" / f"{PROXY}.md", _proxy_md())
    index = combined_artifact_index(engagement, enterprise)
    index.refresh()
    state.init_state(ArtifactRepository(index, scope=UNRESTRICTED), engagement, enterprise)
    yield
    _served.serve_none()


class _Context:
    def __init__(self, store: Any, snapshot_store: Any, vex_store: Any) -> None:
        self.store = store
        self.snapshot_store = snapshot_store
        self.vex_store = vex_store
        self.max_classification = "TLP:RED"

    def is_available(self) -> bool:
        return bool(self.store.is_unlocked())

    def locked_response(self) -> dict[str, object]:
        return {"error": "assurance_store_locked"}


@pytest.fixture()
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, served_model: None) -> Iterator[_Context]:
    import src.infrastructure.assurance.signal_gate as gate
    from src.infrastructure.assurance._snapshot_store import SQLCipherSnapshotStore
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.assurance._vex_assessment_store import SQLCipherVexAssessmentStore
    from tests.support.assurance_store_template import provision_store

    monkeypatch.setattr(gate, "storage_assurance_store_backend", lambda: "sqlcipher")
    monkeypatch.setattr(gate, "storage_assurance_signals_backend", lambda: "sqlcipher-colocated")
    monkeypatch.setattr(gate, "storage_assurance_archive_backend", lambda: "standard")
    db_path = tmp_path / "assurance" / "signals.db"
    provision_store(db_path)
    store = SQLCipherAssuranceStore(db_path)
    store.unlock()
    conn = store._thread_conn_or_none  # noqa: SLF001
    yield _Context(store, SQLCipherSnapshotStore(conn), SQLCipherVexAssessmentStore(conn))
    store.lock()


@pytest.fixture()
def rest(ctx: _Context) -> Iterator[TestClient]:
    from src.infrastructure.rest.routers.assurance._signal_deletion_routes import signal_deletion_router
    from src.infrastructure.rest.routers.assurance._signals_routes import signals_router

    with patch("src.infrastructure.rest.routers.assurance._signals_routes.get_assurance_context", return_value=ctx):
        yield TestClient(build_api_app(signals_router, signal_deletion_router), raise_server_exceptions=False)


def _tools(ctx: _Context, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from src.infrastructure.mcp.assurance_mcp import security_read_tools, security_write_tools

    monkeypatch.setattr(security_read_tools, "get_assurance_context", lambda: ctx)
    monkeypatch.setattr(security_write_tools, "get_assurance_context", lambda: ctx)
    server = MCPServer("test-signal-anchors")
    security_read_tools.register_security_read_tools(server)
    security_write_tools.register_security_write_tools(server)
    return {name: tool.fn for name, tool in server._tool_manager._tools.items()}  # noqa: SLF001


@pytest.fixture()
def mcp(ctx: _Context, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    return _tools(ctx, monkeypatch)


def _ingest_by_rest(client: TestClient, anchor: str, request_id: str) -> Any:
    return client.post(
        f"/api/assurance/arch-artifacts/{anchor}/security-snapshots",
        json={"bom": _BOM, "vulnerabilities": [_ADVISORY], "request_id": request_id},
    )


def _names(answer: Any) -> list[str]:
    return sorted(str(item["name"]) for item in answer["items"])


class TestTheAnchorReader:
    def test_a_proxy_id_describes_the_element_it_stands_for(self, served_model: None) -> None:
        described = anchor_reader_for().describe_anchor(PROXY)

        assert described is not None
        assert (described.entity_id, described.artifact_type) == (ORIGINAL, "application-component")


def test_the_model_asked_is_the_engagement_the_work_is_about(tmp_path: Path) -> None:
    """With several engagements served, each over its own repository, a proxy is read in the engagement the work
    addresses: another engagement's model does not hold it."""
    enterprise = tmp_path / "enterprise-repository"
    _write(enterprise / "model/application/application-component" / f"{ORIGINAL}.md", _original_md())
    holding = tmp_path / "engagements" / "ENG-HOLDS" / "architecture-repository"
    _write(holding / "model/common/global-artifact-reference" / f"{PROXY}.md", _proxy_md())
    other = tmp_path / "engagements" / "ENG-OTHER" / "architecture-repository"
    (other / "model").mkdir(parents=True)
    for name, root in (("ENG-OTHER", other), ("ENG-HOLDS", holding)):
        index = combined_artifact_index(root, enterprise)
        index.refresh()
        _served.serve(
            _served.ServedEngagement(name, ArtifactRepository(index, scope=UNRESTRICTED), root, enterprise),
            beside_the_others=True,
        )
    try:
        with _served.serving("ENG-HOLDS"):
            described = anchor_reader_for().describe_anchor(PROXY)
        with _served.serving("ENG-OTHER"):
            unknown = anchor_reader_for().describe_anchor(PROXY)
    finally:
        _served.serve_none()

    assert described is not None and described.entity_id == ORIGINAL
    assert unknown is None


class TestIngest:
    def test_rest_ingest_by_proxy_id_keys_the_original(self, rest: TestClient, ctx: _Context) -> None:
        made = _ingest_by_rest(rest, PROXY, "by-proxy")

        assert made.status_code == 200, made.text
        assert ctx.snapshot_store.get_active_snapshot(ORIGINAL_KEY)["snapshot_id"] == made.json()["snapshot_id"]

    def test_mcp_ingest_by_proxy_id_replays_the_same_request_made_by_the_original(
        self, rest: TestClient, mcp: dict[str, Any],
    ) -> None:
        first = _ingest_by_rest(rest, ORIGINAL, "one-request").json()

        again = mcp["assurance_ingest_security_signals"](
            PROXY, _BOM, vulnerabilities=[_ADVISORY], request_id="one-request",
        )

        assert (again["status"], again["snapshot_id"]) == ("replayed", first["snapshot_id"])


class TestPerAnchorReads:
    def test_rest_reads_by_proxy_id_answer_the_originals_snapshot(self, rest: TestClient) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200

        for anchor in (PROXY, ORIGINAL):
            components = rest.get(f"/api/assurance/arch-artifacts/{anchor}/security-components").json()
            findings = rest.get(f"/api/assurance/arch-artifacts/{anchor}/security-findings").json()
            metrics = rest.get(f"/api/assurance/arch-artifacts/{anchor}/security-metrics").json()
            assert "urllib3" in _names(components), anchor
            assert findings["total"] == 1, anchor
            assert (metrics["content_state"], metrics["finding_total"]) == ("complete", 1), anchor

    def test_mcp_reads_by_proxy_id_answer_the_originals_snapshot(
        self, rest: TestClient, mcp: dict[str, Any],
    ) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200

        components = mcp["assurance_list_bom_components"](PROXY)
        findings = mcp["assurance_list_vulnerabilities"](assessed_entity_id=PROXY)
        metrics = mcp["assurance_security_metrics"](PROXY)

        assert "urllib3" in _names(components)
        assert findings["total"] == 1
        assert (metrics["content_state"], metrics["finding_total"]) == ("complete", 1)

    def test_impact_names_the_original(self, rest: TestClient) -> None:
        assert _ingest_by_rest(rest, PROXY, "scan").status_code == 200

        impact = rest.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()

        assert [entity["anchor_entity_id"] for entity in impact["affected"]] == [ORIGINAL_KEY]


class TestVex:
    def test_an_assessment_by_proxy_id_is_the_originals(self, rest: TestClient) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200
        [finding] = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL}/security-findings").json()["items"]
        pair = {
            "canonical_component_id": finding["component_purl"],
            "canonical_vulnerability_id": finding["canonical_vulnerability_id"],
        }

        recorded = rest.post(
            f"/api/assurance/arch-artifacts/{PROXY}/vex-assessments",
            json={**pair, "vex_status": "not_affected", "justification": "code_not_reachable"},
        )

        assert recorded.status_code == 200, recorded.text
        listed = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL}/vex-assessments", params=pair).json()
        assert [row["vex_status"] for row in listed["items"]] == ["not_affected"]
        metrics = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL}/security-metrics").json()
        assert metrics["suppressed_finding_count"] == 1


class TestOneElementInEitherSpelling:
    """An element's short and full ids are one anchor: a VEX revision recorded under one is read under the other.

    Old behaviour: an ordinary id was kept in the form it was given, so a snapshot ingested by the short id (stored
    under the stable key) and a suppression the GUI recorded by the full id named one element twice, and the impact
    read, looking VEX up by the snapshot's stored key, did not see the suppression.
    """

    @staticmethod
    def _pair(rest: TestClient) -> dict[str, str]:
        [finding] = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL_KEY}/security-findings").json()["items"]
        return {
            "canonical_component_id": finding["component_purl"],
            "canonical_vulnerability_id": finding["canonical_vulnerability_id"],
        }

    @staticmethod
    def _suppressed(impact: dict[str, Any]) -> list[bool]:
        return [component["suppressed"] for entity in impact["affected"] for component in entity["components"]]

    def test_a_suppression_recorded_by_the_full_id_shows_in_the_impact_of_a_short_id_ingest(
        self, rest: TestClient, mcp: dict[str, Any],
    ) -> None:
        assert _ingest_by_rest(rest, ORIGINAL_KEY, "scan").status_code == 200
        recorded = rest.post(
            f"/api/assurance/arch-artifacts/{ORIGINAL}/vex-assessments",
            json={**self._pair(rest), "vex_status": "not_affected", "justification": "code_not_reachable"},
        )
        assert recorded.status_code == 200, recorded.text

        over_rest = rest.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        over_mcp = mcp["assurance_vulnerability_impact"](VULNERABILITY)

        assert self._suppressed(over_rest) == self._suppressed(over_mcp) == [True]

    def test_a_suppression_recorded_by_the_short_id_counts_in_the_full_ids_metrics(
        self, rest: TestClient, mcp: dict[str, Any],
    ) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200
        recorded = rest.post(
            f"/api/assurance/arch-artifacts/{ORIGINAL_KEY}/vex-assessments",
            json={**self._pair(rest), "vex_status": "not_affected", "justification": "code_not_reachable"},
        )
        assert recorded.status_code == 200, recorded.text

        metrics = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL}/security-metrics").json()

        assert metrics["suppressed_finding_count"] == 1
        assert mcp["assurance_security_metrics"](ORIGINAL)["suppressed_finding_count"] == 1

    def test_a_revision_is_recorded_under_the_stable_key(self, rest: TestClient, ctx: _Context) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200
        pair = self._pair(rest)

        rest.post(f"/api/assurance/arch-artifacts/{ORIGINAL}/vex-assessments",
                  json={**pair, "vex_status": "affected"})

        assert [row["anchor_entity_id"] for row in ctx.vex_store.list_anchor_assessments(ORIGINAL_KEY)] == [
            ORIGINAL_KEY]

    def test_a_revision_stored_under_the_full_id_is_read_under_the_key_and_continued(
        self, rest: TestClient, ctx: _Context,
    ) -> None:
        """A row an earlier version recorded under the id as given is read as the element's, not migrated."""
        assert _ingest_by_rest(rest, ORIGINAL_KEY, "scan").status_code == 200
        pair = self._pair(rest)
        ctx.vex_store.record_vex_assessment(
            anchor_entity_id=ORIGINAL, vex_status="not_affected", justification="code_not_reachable",
            author="earlier", **pair,
        )

        impact = rest.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        again = rest.post(f"/api/assurance/arch-artifacts/{ORIGINAL_KEY}/vex-assessments",
                          json={**pair, "vex_status": "affected"})
        listed = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL_KEY}/vex-assessments", params=pair).json()

        assert self._suppressed(impact) == [True]
        assert again.json()["revision"] == 2
        assert [(row["revision"], row["vex_status"]) for row in listed["items"]] == [
            (1, "not_affected"), (2, "affected")]

    def test_a_revision_stored_under_the_proxy_id_is_the_originals_and_continued(
        self, rest: TestClient, ctx: _Context, mcp: dict[str, Any],
    ) -> None:
        """A row an earlier version recorded under the proxy's id is read as the element's, not migrated.

        Old behaviour: it was read under the proxy's key only, so the element's impact, metrics and revision list
        did not see the suppression, and the next revision was numbered 1 again beside it."""
        assert _ingest_by_rest(rest, ORIGINAL_KEY, "scan").status_code == 200
        pair = self._pair(rest)
        ctx.vex_store.record_vex_assessment(
            anchor_entity_id=PROXY, vex_status="not_affected", justification="code_not_reachable",
            author="earlier", **pair,
        )

        impact = rest.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        metrics = rest.get(f"/api/assurance/arch-artifacts/{ORIGINAL}/security-metrics").json()
        assert self._suppressed(impact) == [True]
        assert metrics["suppressed_finding_count"] == mcp["assurance_security_metrics"](ORIGINAL)[
            "suppressed_finding_count"] == 1

        again = rest.post(f"/api/assurance/arch-artifacts/{ORIGINAL}/vex-assessments",
                          json={**pair, "vex_status": "affected"})
        listed = rest.get(f"/api/assurance/arch-artifacts/{PROXY}/vex-assessments", params=pair).json()

        assert again.json()["revision"] == 2
        assert [(row["revision"], row["vex_status"]) for row in listed["items"]] == [
            (1, "not_affected"), (2, "affected")]


class TestDeletionByAnchor:
    def test_rest_deletion_by_proxy_id_removes_the_originals_snapshots(
        self, rest: TestClient, ctx: _Context,
    ) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200

        deleted = rest.delete(f"/api/assurance/arch-artifacts/{PROXY}/security-snapshots")

        assert deleted.status_code == 200, deleted.text
        assert ctx.snapshot_store.list_snapshots(anchor_entity_id=ORIGINAL_KEY) == []

    def test_mcp_deletion_by_proxy_id_removes_the_originals_snapshots(
        self, rest: TestClient, mcp: dict[str, Any], ctx: _Context,
    ) -> None:
        assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200

        deleted = mcp["assurance_delete_security_snapshot"](anchor_entity_id=PROXY)

        assert deleted["status"] == "deleted", deleted
        assert ctx.snapshot_store.list_snapshots(anchor_entity_id=ORIGINAL_KEY) == []


def test_viewpoint_signal_attributes_of_a_proxy_are_the_originals(rest: TestClient, ctx: _Context) -> None:
    from src.infrastructure.assurance.signal_attribute_capability import AssuranceSignalAttributeCapability

    assert _ingest_by_rest(rest, ORIGINAL, "scan").status_code == 200

    batch = AssuranceSignalAttributeCapability(lambda: ctx).fetch_metrics([PROXY], ["finding_total"])  # type: ignore[arg-type, return-value]

    assert batch.available, batch.note
    assert batch.values == {(PROXY, "finding_total"): 1}


class _Describes:
    """An anchor reader describing each id as `described` says, and any other as itself."""

    def __init__(self, described: dict[str, str]) -> None:
        self._described = described

    def describe_anchor(self, entity_id: str) -> Any:
        from src.domain.assurance.security_signal_snapshot import AnchorDescriptor

        if entity_id == "UNKNOWN@1.x":
            return None
        return AnchorDescriptor(self._described.get(entity_id, entity_id), "application-component")


class TestAnchoredElement:
    def test_a_proxy_id_is_the_element_described(self) -> None:
        from src.application.security_signals.anchor_element import anchored_element

        assert anchored_element(PROXY, _Describes({PROXY: ORIGINAL})) == ORIGINAL_KEY

    def test_an_ordinary_id_is_its_stable_key_in_either_spelling(self) -> None:
        from src.application.security_signals.anchor_element import anchored_element

        described = _Describes({ORIGINAL_KEY: ORIGINAL})
        assert anchored_element(ORIGINAL_KEY, described) == anchored_element(ORIGINAL, described) == ORIGINAL_KEY

    def test_an_id_the_model_does_not_know_is_kept(self) -> None:
        from src.application.security_signals.anchor_element import anchored_element

        assert anchored_element("UNKNOWN@1.x", _Describes({})) == "UNKNOWN@1.x"
