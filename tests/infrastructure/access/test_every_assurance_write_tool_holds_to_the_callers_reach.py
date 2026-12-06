"""Every assurance MCP write tool refuses a record the caller may not see, and writes nothing.

Old behaviour: `assurance_add_analysis_member` and `assurance_remove_analysis_member` called the participation use
case directly, which checked only that both ends existed. An AMBER writer of one engagement drew another
engagement's nodes, and nodes above their clearance, into analyses — and into an analysis they could not see —
while REST refused the same writes with 404. `assurance_assign_provenance`, `assurance_set_fmea_factor` and
`assurance_model_this` had the same gap on both transports. The check now sits in the use cases both transports
call (`write_clearance.within_reach`), and the record is answered as not found.

The register below is the fitness function: every tool the assurance write server registers has a row — the
calls that name a record outside the caller's reach, or the reason it names none — so a later tool cannot skip
the check without a row saying why. Each call is made twice over: once naming another engagement's records,
once naming the caller's own engagement's records above their clearance.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.domain.assurance.fmea_factors import OCCURRENCE, OCCURRENCE_SCALE
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_assurance_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"
#: The architecture element the record out of reach holds a reference to, and one the model still holds.
HIDDEN_REFERENCE = "APP@1712870400.abc123"
SURVIVOR = "APP@1712870401.def456"


@dataclass(frozen=True)
class Records:
    """One engagement's records at one level: what a call names."""

    analysis: str
    node: str
    failure_mode: str
    unprovenanced: str
    edge: str
    group: str | None


@dataclass(frozen=True)
class Scene:
    own: Records
    hidden: Records


Calls = Callable[[Scene], list[dict[str, Any]]]

#: Every tool of the assurance write server: the calls naming a record outside the caller's reach, or why none.
REGISTER: dict[str, Calls | str] = {
    "assurance_create_node": lambda s: [{"analysis_id": s.hidden.analysis, "node_type": "hazard", "name": "X"}],
    "assurance_add_edge": lambda s: [
        {"source_id": s.hidden.node, "target_id": s.own.node, "conn_type": "leads-to"},
        {"source_id": s.own.node, "target_id": s.hidden.node, "conn_type": "leads-to"},
    ],
    "assurance_edit_node": lambda s: [{"node_id": s.hidden.node, "name": "Renamed"}],
    "assurance_delete_node": lambda s: [{"node_id": s.hidden.node}],
    "assurance_delete_edge": lambda s: [{"edge_id": s.hidden.edge}],
    "assurance_assign_provenance": lambda s: [
        {"node_id": s.hidden.unprovenanced, "analysis_id": s.own.analysis},
        {"node_id": s.own.unprovenanced, "analysis_id": s.hidden.analysis},
    ],
    "assurance_update_analysis": lambda s: [{"analysis_id": s.hidden.analysis, "name": "Renamed"}],
    "assurance_delete_analysis": lambda s: [{"analysis_id": s.hidden.analysis}],
    "assurance_set_fmea_factor": lambda s: [{
        "node_id": s.hidden.failure_mode, "factor": OCCURRENCE, "value": OCCURRENCE_SCALE[0],
        "justification": "Rated", "basis_digest": "sha256:basis",
    }],
    "assurance_seal_baseline": lambda s: [{"analysis_id": s.hidden.analysis}],
    "assurance_register_arch_ref": lambda s: [{
        "assurance_node_id": s.hidden.node, "arch_artifact_id": "APP@1.abc.target", "ref_type": "binds-to",
    }],
    "assurance_remove_arch_ref": lambda s: [{
        "assurance_node_id": s.hidden.node, "arch_artifact_id": HIDDEN_REFERENCE, "ref_type": "binds-to",
    }],
    "assurance_retarget_arch_refs": (
        "names two architecture elements and no record; a reference on a record out of reach stays, held in "
        "test_retargeting_leaves_a_reference_out_of_reach_where_it_is"
    ),
    "assurance_model_this": lambda s: [{
        "assurance_node_id": s.hidden.node, "suggested_arch_type": "application-component", "suggested_name": "X",
    }],
    "assurance_delete_group": lambda s: [] if s.hidden.group is None else [{"group_id": s.hidden.group}],
    "assurance_file_analysis": lambda s: [
        {"analysis_id": s.hidden.analysis, "group_id": None},
        *([] if s.hidden.group is None else [{"analysis_id": s.own.analysis, "group_id": s.hidden.group}]),
    ],
    "assurance_add_analysis_member": lambda s: [
        {"analysis_id": s.own.analysis, "node_id": s.hidden.node},
        {"analysis_id": s.hidden.analysis, "node_id": s.own.node},
    ],
    "assurance_remove_analysis_member": lambda s: [
        {"analysis_id": s.own.analysis, "node_id": s.hidden.node},
        {"analysis_id": s.hidden.analysis, "node_id": s.own.node},
    ],
    "assurance_create_analysis": "names no record: what it makes is recorded under the addressed engagement",
    "assurance_create_group": "names no record: what it makes is recorded under the addressed engagement",
    "assurance_promotion_preflight": "reads the caller's exposed graph and writes nothing",
    "assurance_reconcile_aibom": "compares the two component lists it is given and reads no record",
    "assurance_ingest_security_signals": (
        "names an architecture anchor of the addressed engagement; held in "
        "test_each_engagement_holds_its_own_active_snapshot_of_an_element"
    ),
    "assurance_record_vex_assessment": (
        "names a finding, held to the caller's reach in vex.record_vex_assessment; held in "
        "test_an_mcp_write_about_a_finding_they_do_not_see_is_not_found_and_records_nothing"
    ),
    "assurance_delete_security_snapshot": (
        "held to the caller's reach in signal_deletion; held in "
        "test_each_engagement_holds_its_own_active_snapshot_of_an_element"
    ),
}

REFUSALS = {"not_found", "not_a_failure_mode"}


def _registered() -> set[str]:
    server = mcp_assurance_server.mcp_assurance_write
    return {tool.name for tool in server._tool_manager.list_tools()}  # noqa: SLF001 - the registration is the subject


def test_every_registered_write_tool_has_a_row() -> None:
    assert set(REGISTER) == _registered()


@pytest.fixture()
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Any, Any]]:
    from src.infrastructure.assurance._archive import SQLCipherAssuranceArchive
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        log = SQLCipherAssuranceArchive(opened._thread_conn_or_none)  # noqa: SLF001
        log.append("CREATE_ANALYSIS", payload={})
        bundle = SimpleNamespace(
            store=opened, archive=log, snapshot_store=None, vex_store=None,
            store_backend="sqlcipher", signals_backend="sqlcipher", archive_backend="standard",
        )
        monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: bundle)
        yield opened, log


@pytest.fixture()
def served(tmp_path: Path) -> Iterator[ServedAccounts]:
    for name in (ENGAGEMENT, OTHER):
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(ENGAGEMENT, None), (OTHER, None)],
    )
    _served.serve_none()


def _records(store: Any, engagement: str, tlp: str, *, with_group: bool) -> Records:
    analysis = store.create_analysis(f"Analysis {engagement} {tlp}", "FMEA", tlp=tlp, engagement=engagement)

    def node(node_type: str, name: str, **fields: Any) -> str:
        return str(store.create_node(node_type, name, tlp=tlp, engagement=engagement, **fields))

    hazard = node("hazard", "Hazard", analysis_id=analysis)
    other = node("control-structure-node", "Controller", analysis_id=analysis, binding_status="unbound-pending")
    return Records(
        analysis=analysis,
        node=other,
        failure_mode=node("failure-mode", "Failure", analysis_id=analysis),
        unprovenanced=node("hazard", "Unprovenanced"),
        edge=str(store.add_edge(other, hazard, "leads-to", engagement=engagement)),
        group=store.create_group(f"Group {engagement}", engagement=engagement) if with_group else None,
    )


def _scene(store: Any, hidden: str) -> Scene:
    own = _records(store, ENGAGEMENT, TLP_AMBER, with_group=True)
    unseen = (
        _records(store, OTHER, TLP_AMBER, with_group=True) if hidden == "elsewhere"
        else _records(store, ENGAGEMENT, TLP_RED, with_group=False)
    )
    store.add_analysis_member(own.analysis, unseen.node)
    store.add_analysis_member(unseen.analysis, own.node)
    store.register_arch_ref(unseen.node, HIDDEN_REFERENCE, "binds-to")
    return Scene(own=own, hidden=unseen)


def _state(store: Any, log: Any) -> tuple[object, ...]:
    analyses = store.list_analyses()
    nodes = store.list_nodes()
    return (
        analyses, nodes, store.list_edges(), store.list_groups(), store.list_arch_refs(),
        {str(a["analysis_id"]): store.list_analysis_members(str(a["analysis_id"])) for a in analyses},
        store.read_fmea_assessments([str(n["node_id"]) for n in nodes]),
        log.list_baselines(), len(log.list_entries(limit=10_000)),
    )


def _called(served: ServedAccounts, holder: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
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


_SWEPT = sorted(tool for tool, row in REGISTER.items() if callable(row))


@pytest.mark.parametrize("hidden", ["elsewhere", "above"])
@pytest.mark.parametrize("tool", _SWEPT)
def test_a_record_outside_the_callers_reach_is_not_found_and_nothing_is_written(
    served: ServedAccounts, archive: tuple[Any, Any], tool: str, hidden: str,
) -> None:
    store, log = archive
    scene = _scene(store, hidden)
    writer = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
    row = REGISTER[tool]
    assert callable(row)
    before = _state(store, log)

    for arguments in row(scene):
        answer = _called(served, writer, tool, arguments)

        assert answer.get("error", {}).get("code") in REFUSALS, (arguments, answer)
        assert _state(store, log) == before, arguments


@pytest.mark.parametrize("tool", ["assurance_add_analysis_member", "assurance_remove_analysis_member"])
def test_a_participation_between_records_the_caller_sees_is_written(
    served: ServedAccounts, archive: tuple[Any, Any], tool: str,
) -> None:
    """The guard refuses what is out of reach only: the writer's own analysis and node still join and part."""
    store, _log = archive
    own = _records(store, ENGAGEMENT, TLP_AMBER, with_group=False)
    borrower = store.create_analysis("Borrower", "FMEA", tlp=TLP_AMBER, engagement=ENGAGEMENT)
    if tool == "assurance_remove_analysis_member":
        store.add_analysis_member(borrower, own.node)
    writer = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

    answer = _called(served, writer, tool, {"analysis_id": borrower, "node_id": own.node})

    assert answer.get("participating") is (tool == "assurance_add_analysis_member"), answer
    assert (own.node in store.list_analysis_members(borrower)) is (tool == "assurance_add_analysis_member")


@pytest.mark.parametrize("hidden", ["elsewhere", "above"])
def test_rest_shares_the_guard_for_provenance_and_factor_judgements(
    served: ServedAccounts, archive: tuple[Any, Any], hidden: str,
) -> None:
    """The REST twins pass the same use cases, so they refuse the same records: 404, nothing written."""
    store, log = archive
    scene = _scene(store, hidden)
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "ada").status_code == 200
    before = _state(store, log)

    provenance = browser.put(
        f"/api/assurance/nodes/{scene.hidden.unprovenanced}/provenance",
        json={"analysis_id": scene.own.analysis}, headers=served.page_headers,
    )
    factor = browser.post(
        f"/api/assurance/nodes/{scene.hidden.failure_mode}/factor-assessments", headers=served.page_headers,
        json={"factor": OCCURRENCE, "value": OCCURRENCE_SCALE[0], "justification": "Rated", "basis_digest": "d"},
    )

    assert (provenance.status_code, factor.status_code) == (404, 404), (provenance.text, factor.text)
    assert _state(store, log) == before


class _ModelHoldingTheSurvivor:
    def get_entity(self, artifact_id: str) -> Any:
        found = artifact_id == SURVIVOR
        return SimpleNamespace(artifact_type="application-component", extra={}) if found else None


@pytest.mark.parametrize("hidden", ["elsewhere", "above"])
def test_retargeting_leaves_a_reference_out_of_reach_where_it_is(
    served: ServedAccounts, archive: tuple[Any, Any], hidden: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one write tool that names no record: it moves what the caller can write and nothing else. A record
    above clearance is said with `visibility_limited`; another engagement's is not said at all, because its
    reference names another repository's element."""
    from src.infrastructure.mcp.assurance_mcp import baseline_write_tools

    monkeypatch.setattr(baseline_write_tools, "shared_artifact_lookup", _ModelHoldingTheSurvivor)
    store, log = archive
    scene = _scene(store, hidden)
    writer = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
    before = _state(store, log)

    answer = _called(served, writer, "assurance_retarget_arch_refs", {
        "from_arch_artifact_id": HIDDEN_REFERENCE, "to_arch_artifact_id": SURVIVOR, "dry_run": False,
    })

    assert answer.get("moved") == [], answer
    assert answer.get("visibility_limited") is (hidden == "above"), answer
    assert scene.hidden.node not in repr(answer)
    assert _state(store, log) == before


@pytest.mark.parametrize("hidden", ["elsewhere", "above"])
def test_rest_holds_removing_and_retargeting_a_reference_to_the_callers_reach(
    served: ServedAccounts, archive: tuple[Any, Any], hidden: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reference on a record out of reach is not found when removed, and stays when references are
    re-targeted — said with `visibility_limited` for a record above clearance, and not at all for another
    engagement's, whose reference names another repository's element."""
    from src.infrastructure.rest.routers.assurance import _archive_routes

    monkeypatch.setattr(_archive_routes, "shared_artifact_lookup", _ModelHoldingTheSurvivor)
    store, log = archive
    scene = _scene(store, hidden)
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "ada").status_code == 200
    before = _state(store, log)

    removal = browser.delete("/api/assurance/arch-refs", headers=served.page_headers, params={
        "assurance_node_id": scene.hidden.node, "arch_artifact_id": HIDDEN_REFERENCE, "ref_type": "binds-to",
    })
    move = browser.post(
        "/api/assurance/arch-refs/retarget", headers=served.page_headers,
        json={"from_arch_artifact_id": HIDDEN_REFERENCE, "to_arch_artifact_id": SURVIVOR, "dry_run": False},
    )

    assert (removal.status_code, move.status_code) == (404, 200), (removal.text, move.text)
    assert move.json()["moved"] == []
    assert move.json()["visibility_limited"] is (hidden == "above")
    assert scene.hidden.node not in move.text
    assert _state(store, log) == before


def test_rest_removes_and_retargets_a_reference_the_caller_can_write(
    served: ServedAccounts, archive: tuple[Any, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The guard refuses what is out of reach only."""
    from src.infrastructure.rest.routers.assurance import _archive_routes

    monkeypatch.setattr(_archive_routes, "shared_artifact_lookup", _ModelHoldingTheSurvivor)
    store, _log = archive
    own = _records(store, ENGAGEMENT, TLP_AMBER, with_group=False)
    store.register_arch_ref(own.node, HIDDEN_REFERENCE, "binds-to")
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "ada").status_code == 200

    move = browser.post(
        "/api/assurance/arch-refs/retarget", headers=served.page_headers,
        json={"from_arch_artifact_id": HIDDEN_REFERENCE, "to_arch_artifact_id": SURVIVOR, "dry_run": False},
    )
    removal = browser.delete("/api/assurance/arch-refs", headers=served.page_headers, params={
        "assurance_node_id": own.node, "arch_artifact_id": SURVIVOR, "ref_type": "binds-to",
    })

    assert (move.status_code, removal.status_code) == (200, 204), (move.text, removal.text)
    assert move.json()["moved_count"] == 1
    assert store.list_arch_refs() == []
