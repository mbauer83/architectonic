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


def _ingested(
    opened: SimpleNamespace, engagement: str, components: dict[str, str],
    reported: dict[str, list[str]] | None = None,
) -> None:
    """An active snapshot of `engagement` for the anchor: one component per id at its level, each with a finding of
    the vulnerability, reported under its `reported` identifiers where given.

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
        findings=[
            {"component_id": cid, "external_ids": (reported or {}).get(cid, [VULNERABILITY])} for cid in components
        ],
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
    "metrics": f"/api/assurance/arch-artifacts/{ANCHOR}/security-metrics",
}
_MCP: dict[str, tuple[str, dict[str, Any]]] = {
    "nodes": ("assurance_list_nodes", {}),
    "components": ("assurance_list_bom_components", {"anchor_entity_id": ANCHOR}),
    "findings": ("assurance_list_vulnerabilities", {"assessed_entity_id": ANCHOR}),
    "every finding": ("assurance_list_vulnerabilities", {}),
    "impact": ("assurance_vulnerability_impact", {"identifier": VULNERABILITY}),
    "metrics": ("assurance_security_metrics", {"anchor_entity_id": ANCHOR}),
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
    for surface in ("REST metrics", "MCP metrics"):
        assert beside[surface]["content_state"] == without[surface]["content_state"] == "visibility_limited", surface


#: Identifiers only records the reader cannot see report: an alias another engagement's scan used, an alias a
#: finding above the clearance used, and a vulnerability only another engagement's scan found.
ANOTHER_ENGAGEMENTS_ALIAS = "GHSA-OTHR-0000-0000"
AN_ALIAS_ABOVE_THE_CLEARANCE = "PYSEC-2026-4242"
ANOTHER_ENGAGEMENTS_VULNERABILITY = "CVE-2026-9999"
NOTHING_REPORTS = "CVE-2099-0001"


def _store_of_identifiers(tmp_path: Path, name: str, *, with_hidden: bool) -> SimpleNamespace:
    """The reader's engagement reports the vulnerability under one identifier. With `with_hidden`, another
    engagement's scan also reports it under a second and reports a second vulnerability, and a finding above the
    reader's clearance reports it under a third: the store merges all three into one vulnerability."""
    opened = _opened(tmp_path / name / "store.db")
    here = {"C1": TLP_AMBER}
    reported = {"C1": [VULNERABILITY]}
    if with_hidden:
        _ingested(opened, OTHER, {"C1": TLP_AMBER, "C3": TLP_AMBER}, {
            "C1": [VULNERABILITY, ANOTHER_ENGAGEMENTS_ALIAS], "C3": [ANOTHER_ENGAGEMENTS_VULNERABILITY],
        })
        here["C2"] = TLP_RED
        reported["C2"] = [VULNERABILITY, AN_ALIAS_ABOVE_THE_CLEARANCE]
    _ingested(opened, ENGAGEMENT, here, reported)
    return opened


def _impacts(served: ServedAccounts, reader: Any) -> dict[str, Any]:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "bo").status_code == 200
    answers: dict[str, Any] = {}
    for identifier in (
        VULNERABILITY, ANOTHER_ENGAGEMENTS_ALIAS, AN_ALIAS_ABOVE_THE_CLEARANCE, ANOTHER_ENGAGEMENTS_VULNERABILITY,
        NOTHING_REPORTS,
    ):
        answer = browser.get(f"/api/assurance/vulnerabilities/{identifier}/impact")
        body = answer.json()
        if isinstance(body.get("detail"), dict):
            body["detail"].pop("request_id", None)  # each request's own, whatever it asks
        answers[f"REST {identifier}"] = (answer.status_code, body)
        answers[f"MCP {identifier}"] = _tool(
            served, reader, "assurance_vulnerability_impact", {"identifier": identifier})
    return answers


def test_an_identifier_only_hidden_records_report_answers_as_one_nothing_reports(
    served: ServedAccounts, current: SimpleNamespace, tmp_path: Path,
) -> None:
    """Old behaviour: whether a vulnerability was known, and every identifier it was known by, were answered from
    the store's alias table, which merges every engagement's and every classification's reports. A reader asking
    by an identifier only another engagement's scan used was told it was known, with its affected list empty, and
    the identifiers above their clearance were listed beside the one they asked by."""
    reader = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
    stores = {
        hidden: _store_of_identifiers(tmp_path, f"identifiers-{hidden}", with_hidden=hidden) for hidden in (False, True)
    }
    answers = {}
    for hidden, opened in stores.items():
        current.bundle = opened
        answers[hidden] = _impacts(served, reader)
        opened.store.lock()

    without, beside = answers[False], answers[True]
    unknown_rest, unknown_mcp = without[f"REST {NOTHING_REPORTS}"], without[f"MCP {NOTHING_REPORTS}"]
    assert unknown_rest[0] == 404 and unknown_mcp["found"] is False
    for identifier in (ANOTHER_ENGAGEMENTS_ALIAS, AN_ALIAS_ABOVE_THE_CLEARANCE, ANOTHER_ENGAGEMENTS_VULNERABILITY):
        assert beside[f"REST {identifier}"] == unknown_rest, identifier
        assert beside[f"MCP {identifier}"] == unknown_mcp, identifier
    for transport in ("REST", "MCP"):
        seen, hidden = without[f"{transport} {VULNERABILITY}"], beside[f"{transport} {VULNERABILITY}"]
        if transport == "REST":
            (seen_status, seen), (hidden_status, hidden) = seen, hidden
            assert seen_status == hidden_status == 200
        assert seen["found"] is hidden["found"] is True
        assert hidden["aliases"] == seen["aliases"] == [VULNERABILITY], transport
        assert _shape(hidden) == _shape(seen), transport


def _store_of_snapshots(tmp_path: Path, name: str, *, with_hidden: bool) -> SimpleNamespace:
    """No active snapshot the reader may see. With `with_hidden`, another engagement's snapshot of the element and
    one of the reader's engagement classified above their clearance."""
    opened = _opened(tmp_path / name / "store.db")
    if with_hidden:
        _ingested(opened, OTHER, {"C1": TLP_AMBER})
        _ingested(opened, ENGAGEMENT, {"C1": TLP_AMBER})
        connection = opened.store._thread_conn_or_none()  # noqa: SLF001
        connection.execute(
            "UPDATE security_signal_snapshots SET tlp = ? WHERE engagement = ?", (TLP_RED, ENGAGEMENT))
        connection.commit()
    return opened


def test_a_snapshot_the_reader_cannot_see_answers_the_metrics_as_none(
    served: ServedAccounts, current: SimpleNamespace, tmp_path: Path,
) -> None:
    """Old behaviour: the metrics answered from the active snapshot of the reader's engagement whatever its level,
    and decided ``content_state`` and ``visibility_limited`` by whether its records had in fact been held back — so
    a reader learnt that a snapshot above their clearance existed, and that it held something."""
    reader = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
    stores = {
        hidden: _store_of_snapshots(tmp_path, f"snapshots-{hidden}", with_hidden=hidden) for hidden in (False, True)
    }
    answers = {}
    for hidden, opened in stores.items():
        current.bundle = opened
        browser = served.client(origin=HTTPS)
        assert served.log_in(browser, "bo").status_code == 200
        answer = browser.get(_REST["metrics"])
        assert answer.status_code == 200, answer.text
        answers[hidden] = {"REST": answer.json(), "MCP": _tool(served, reader, *_MCP["metrics"])}
        opened.store.lock()

    for transport in ("REST", "MCP"):
        assert answers[False][transport]["content_state"] == "no_active_snapshot", transport
        assert answers[True][transport] == answers[False][transport], transport
