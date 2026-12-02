"""No assurance answer counts what its reader cannot see, over REST or MCP.

Old behaviour: the MCP node listing answered ``withheld``, the REST and MCP security component and finding lists
answered ``withheld``, and the vulnerability impact answered ``withheld_count`` with a note reading "N record(s)
are above your classification ceiling". Each was the number of records the reader could not see — those above
their clearance, and for nodes and impact also those of another engagement — which the documented rule forbids:
withheld content is not counted, mentioned or hinted at.

Now each says at most ``visibility_limited``, the exposure policy's ceiling notice: whether the reader's view
may be partial, never by how much, and nothing of another engagement.

The test reads every surface twice, over two stores that differ only by one record hidden by clearance and one
hidden by engagement, and asserts the answers agree in every key, number and yes-or-no — only an identifier
the store minted may differ. Every store here is a scratch store under the test's own directory.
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

from src.application.access.default_policies import READER
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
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
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"
ANCHOR = "APP@1.aaaaaa"
VULNERABILITY = "CVE-2026-4242"


@pytest.fixture()
def serving(tmp_path: Path) -> Iterator[list[str]]:
    names = [ENGAGEMENT, OTHER]
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield names
    _served.serve_none()


@pytest.fixture()
def served(tmp_path: Path, serving: list[str]) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(name, None) for name in serving],
    )


@pytest.fixture()
def current(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The store the application reads, swapped between the two the test compares."""
    holder = SimpleNamespace(bundle=None)
    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: holder.bundle)
    monkeypatch.setattr(AssuranceContext, "max_classification", property(lambda _self: TLP_RED))
    return holder


def _opened(db: Path) -> SimpleNamespace:
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore

    store = SQLCipherAssuranceStore(
        provision_store(db), sole_engagement=served_engagement_upgrade.sole_served_engagement,
    )
    store.unlock()
    return SimpleNamespace(
        store=store, archive=SimpleNamespace(append=lambda *_a, **_k: None),
        snapshot_store=SQLCipherSnapshotStore(store._thread_conn_or_none),  # noqa: SLF001
        vex_store=SQLCipherVexAssessmentStore(store._thread_conn_or_none),  # noqa: SLF001
        store_backend="sqlcipher", signals_backend="sqlcipher-colocated", archive_backend="standard",
    )


def _ingested(opened: SimpleNamespace, engagement: str, components: dict[str, str]) -> None:
    """An active snapshot of `engagement` for the anchor: one component per id at its level, each with a finding.

    No write path sets a security record's level after ingest, so the levels are written here directly."""
    snapshots = opened.snapshot_store
    snapshot_id = f"SNAP@{engagement}"
    snapshots.create_staging_snapshot(
        snapshot_id=snapshot_id, anchor_entity_id=ANCHOR, request_id=f"r-{snapshot_id}",
        request_payload_digest=f"d-{snapshot_id}", engagement=engagement,
    )
    snapshots.populate_snapshot(
        snapshot_id,
        components=[
            {"component_id": cid, "name": f"lib-{cid}", "purl": f"pkg:pypi/lib-{cid}@1", "tlp": tlp}
            for cid, tlp in components.items()
        ],
        findings=[{"component_id": cid, "external_ids": [VULNERABILITY]} for cid in components],
    )
    connection = opened.store._thread_conn_or_none()  # noqa: SLF001
    for cid, tlp in components.items():
        connection.execute(
            "UPDATE snapshot_components SET tlp = ? WHERE snapshot_id = ? AND source_component_id = ?",
            (tlp, snapshot_id, cid),
        )
        connection.execute(
            "UPDATE snapshot_vulnerability_findings SET tlp = ? WHERE component_id IN "
            "(SELECT component_id FROM snapshot_components WHERE snapshot_id = ? AND source_component_id = ?)",
            (tlp, snapshot_id, cid),
        )
    connection.commit()
    snapshots.complete_snapshot(snapshot_id)
    snapshots.activate_snapshot(snapshot_id)


def _store(tmp_path: Path, name: str, *, with_hidden: bool) -> SimpleNamespace:
    """What the reader sees: one AMBER node and one AMBER component with its finding, in their engagement. With
    `with_hidden`, also a TLP:RED node and component of that engagement, and an AMBER node and snapshot of the
    other engagement on the same element."""
    opened = _opened(tmp_path / name / "store.db")
    opened.store.create_node("hazard", "Seen", tlp=TLP_AMBER, engagement=ENGAGEMENT)
    here = {"C1": TLP_AMBER}
    if with_hidden:
        opened.store.create_node("hazard", "Above the clearance", tlp=TLP_RED, engagement=ENGAGEMENT)
        opened.store.create_node("hazard", "Of another engagement", tlp=TLP_AMBER, engagement=OTHER)
        here["C2"] = TLP_RED
        _ingested(opened, OTHER, {"C1": TLP_AMBER})
    _ingested(opened, ENGAGEMENT, here)
    return opened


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


_REST = {
    "nodes": "/api/assurance/nodes",
    "components": f"/api/assurance/arch-artifacts/{ANCHOR}/security-components",
    "findings": f"/api/assurance/arch-artifacts/{ANCHOR}/security-findings",
    "impact": f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact",
}
_MCP: dict[str, tuple[str, dict[str, Any]]] = {
    "nodes": ("assurance_list_nodes", {}),
    "components": ("assurance_list_bom_components", {"anchor_entity_id": ANCHOR}),
    "findings": ("assurance_list_vulnerabilities", {"assessed_entity_id": ANCHOR}),
    "every finding": ("assurance_list_vulnerabilities", {}),
    "impact": ("assurance_vulnerability_impact", {"identifier": VULNERABILITY}),
}


def _answers(served: ServedAccounts, reader: Any) -> dict[str, Any]:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "bo").status_code == 200
    rest = {}
    for surface, path in _REST.items():
        answer = browser.get(path)
        assert answer.status_code == 200, (surface, answer.text)
        rest[f"REST {surface}"] = answer.json()
    return {**rest, **{f"MCP {surface}": _tool(served, reader, *call) for surface, call in _MCP.items()}}


def _shape(answer: Any) -> Any:
    """`answer` with every string blanked: its keys, numbers, yes-or-noes and list lengths are what remain."""
    if isinstance(answer, dict):
        return {key: _shape(value) for key, value in answer.items()}
    if isinstance(answer, list):
        return [_shape(value) for value in answer]
    return "" if isinstance(answer, str) else answer


def test_records_hidden_by_clearance_or_engagement_change_no_number_in_any_answer(
    served: ServedAccounts, current: SimpleNamespace, tmp_path: Path,
) -> None:
    reader = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
    stores = {hidden: _store(tmp_path, f"with-hidden-{hidden}", with_hidden=hidden) for hidden in (False, True)}
    answers = {}
    for hidden, opened in stores.items():
        current.bundle = opened
        answers[hidden] = _answers(served, reader)
        opened.store.lock()

    without, beside = answers[False], answers[True]
    assert without["REST nodes"]["items"] and without["MCP components"]["items"], "the reader sees something"
    for surface in without:
        assert _shape(beside[surface]) == _shape(without[surface]), surface
        assert beside[surface].get("notes") == without[surface].get("notes"), surface
