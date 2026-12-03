"""A failure mode on a hub can still be read, and the read still carries its digests.

The occurrence evidence states one fact per stand-in pair that shares a provider, so on an element
with many siblings it runs to hundreds of lines. Both MCP reads of a failure mode answered the whole
draft, and on such an element the answer was refused as over its budget — with nothing to narrow by,
because neither read took an argument that made it smaller. The digest a judgement is recorded
against was then unreadable through MCP, for exactly the elements most worth judging.

Both reads now state the evidence as a matrix page does — the first facts of each kind, and how many
there are — and `assurance_fmea_factors` answers the whole draft when asked with `detail='full'`.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import anyio
import pytest
import yaml  # type: ignore[import-untyped]
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams
from mcp.types import TextContent
from starlette.testclient import TestClient

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_evidence_table import FACTS_PER_KIND
from src.application.response_contract import CLASS_BUDGETS
from src.domain.assurance.fmea_structural_signals import TypedEdge
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from tests.support.api_app import build_api_app

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HUB = "APP@1800000001.hubhub"
DEPENDENT = "APP@1800000002.depend"
PROVIDER = "APP@1800000003.provid"
SIBLINGS = 400
FACTORS = ("severity", "occurrence", "detectability")


def _serving(number: int, source: str, target: str) -> TypedEdge:
    return TypedEdge(f"edge-{number}", source, target, "archimate-serving", "dependency", 4)


def _hub_basis() -> ArchitectureBasis:
    """One dependent served by the hub and by every sibling, all of them relying on one provider."""
    stand_ins = [HUB, *(f"APP@18000001{n:02d}.sibling" for n in range(SIBLINGS))]
    edges = [
        edge
        for number, stand_in in enumerate(stand_ins)
        for edge in (
            _serving(2 * number, DEPENDENT, stand_in),
            _serving(2 * number + 1, stand_in, PROVIDER),
        )
    ]
    return ArchitectureBasis(edges=tuple(edges), assembled=True)


@pytest.fixture()
def failure_mode_on_a_hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from src.infrastructure.assurance import architecture_basis
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.mcp.assurance_mcp import fmea_read_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "hub.db"
    provision_store(db_path)
    opened = SQLCipherAssuranceStore(db_path)
    opened.unlock()
    analysis = str(opened.create_analysis("Hub failure modes", "FMEA", tlp="TLP:WHITE"))
    controller = str(opened.create_node("control-structure-node", "Controller", analysis_id=analysis))
    opened.register_arch_ref(controller, HUB, "binds-to")
    node_id = str(opened.create_node(
        "failure-mode", "Hub stops", failure_type="no-function", analysis_id=analysis,
    ))
    opened.register_arch_ref(node_id, HUB, "binds-to")

    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: SimpleNamespace(store=opened))
    monkeypatch.setattr(fmea_read_tools, "current_architecture_basis", _hub_basis)
    monkeypatch.setattr(architecture_basis, "current_architecture_basis", _hub_basis)
    yield node_id
    opened.lock()


def _call(tool: str, **arguments: object) -> dict[str, Any]:
    """The answer as a client is sent it: through a session, where the response budget is applied —
    `server.call_tool` bypasses the handler that applies it. A refusal answers `{"error": …}`."""
    answered: dict[str, Any] = {}

    async def session() -> None:
        lowlevel = mcp_assurance_read._lowlevel_server  # noqa: SLF001
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            async with anyio.create_task_group() as group:
                group.start_soon(
                    lambda: lowlevel.run(
                        server_streams[0], server_streams[1], lowlevel.create_initialization_options(),
                    ),
                )
                async with ClientSession(client_streams[0], client_streams[1]) as client:
                    await client.initialize()
                    answered["result"] = await client.call_tool(tool, arguments)
                group.cancel_scope.cancel()

    anyio.run(session)
    result = answered["result"]
    if result.is_error:
        text = next(block.text for block in result.content if isinstance(block, TextContent))
        return dict(yaml.safe_load(text))
    return dict(result.structured_content)


def _digests(report: dict[str, Any]) -> dict[str, str]:
    return {name: report["factors"][name]["basis_digest"] for name in FACTORS}


def test_the_fixture_is_a_hub_whose_whole_evidence_is_over_the_budget(failure_mode_on_a_hub: str) -> None:
    """Otherwise the tests below would pass against a read that bounds nothing."""
    whole = _call("assurance_fmea_factors", node_id=failure_mode_on_a_hub, detail="full")

    assert whole["error"]["code"] == "response_too_large"
    assert whole["error"]["details"]["narrow_by"] == ["detail"]
    assert whole["error"]["details"]["response_bytes"] > (CLASS_BUDGETS["item"].mcp or 0)


def test_reading_the_node_answers_its_factors_and_their_digests(failure_mode_on_a_hub: str) -> None:
    answer = _call("assurance_read_node", node_id=failure_mode_on_a_hub)

    assert "error" not in answer, answer.get("error")
    report = answer["factor_report"]
    assert all(_digests(report).values())
    evidence = report["occurrence_evidence"]
    assert evidence["capped_kinds"]["common-cause"] == {"count": SIBLINGS, "shown": FACTS_PER_KIND}


def test_the_factors_read_answers_the_same_report_by_default(failure_mode_on_a_hub: str) -> None:
    by_node = _call("assurance_read_node", node_id=failure_mode_on_a_hub)["factor_report"]
    by_factors = _call("assurance_fmea_factors", node_id=failure_mode_on_a_hub)

    assert by_factors == by_node


class _Context:
    def __init__(self, store: Any) -> None:
        self.store = store
        self.archive = None
        self.max_classification = "TLP:RED"

    def is_available(self) -> bool:
        return bool(self.store.is_unlocked())


def _whole_report_over_rest(node_id: str) -> dict[str, Any]:
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from src.infrastructure.rest.routers.assurance import _fmea_routes

    store = AssuranceContext._bundle(None).store  # type: ignore[arg-type]  # noqa: SLF001
    with (
        patch.object(_fmea_routes, "get_assurance_context", return_value=_Context(store)),
        patch.object(_fmea_routes, "current_architecture_basis", _hub_basis),
    ):
        client = TestClient(build_api_app(_fmea_routes.fmea_router), raise_server_exceptions=False)
        response = client.get(f"/api/assurance/nodes/{node_id}/factors")
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_capping_the_evidence_does_not_move_the_digest(failure_mode_on_a_hub: str) -> None:
    """The digest is of every fact, so a judgement recorded against the short answer still applies.

    The REST read states the whole draft — its budget holds it, and the recording form quotes it."""
    whole = _whole_report_over_rest(failure_mode_on_a_hub)

    stated = _call("assurance_fmea_factors", node_id=failure_mode_on_a_hub)

    assert _digests(stated) == _digests(whole)
    whole_draft = whole["occurrence_evidence"]["rationale_draft"]
    assert whole_draft.count("\n") + 1 > SIBLINGS
    assert stated["occurrence_evidence"]["rationale_draft"] in whole_draft

