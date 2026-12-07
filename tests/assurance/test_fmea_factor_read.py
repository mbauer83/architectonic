"""Every failure mode can say what its factors are, including one no matrix cell holds.

A judgement is recorded against the digest of the basis it was made on, so a failure mode whose
factors cannot be read cannot be judged. The report used to be found by building the failure mode's
matrix row and picking its cell, and was null in four cases, none of them "this failure mode has no
factors": bound to no element; bound to an element no control structure names; with a `failure_type`
that is no guideword; and sharing its (element, guideword) with another failure mode — of the same
analysis or of another one — which then took the cell.

Each case is asked of both MCP reads (`assurance_read_node`'s `factor_report` and
`assurance_fmea_factors`) and of the REST route, and each answer must say which case applies.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from tests.support.api_app import build_api_app

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

NOMINATED = "APP@1800000001.nomina"
UNNAMED = "APP@1800000002.unname"


def _basis() -> ArchitectureBasis:
    return ArchitectureBasis(assembled=True)


@dataclass(frozen=True)
class _Store:
    store: Any
    analysis: str
    other_analysis: str


@pytest.fixture()
def staged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from src.infrastructure.assurance import architecture_basis
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.mcp.assurance_mcp import fmea_read_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "factors.db"
    provision_store(db_path)
    opened = SQLCipherAssuranceStore(db_path)
    opened.unlock()
    analysis = str(opened.create_analysis("Pump failure modes", "FMEA", tlp="TLP:WHITE"))
    other = str(opened.create_analysis("Second look at the pump", "FMEA", tlp="TLP:WHITE"))
    controller = str(opened.create_node("control-structure-node", "Controller", analysis_id=analysis))
    opened.register_arch_ref(controller, NOMINATED, "binds-to")

    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: SimpleNamespace(store=opened))
    monkeypatch.setattr(fmea_read_tools, "current_architecture_basis", _basis)
    monkeypatch.setattr(architecture_basis, "current_architecture_basis", _basis)
    yield _Store(opened, analysis, other)
    opened.lock()


def _failure_mode(
    staged: _Store,
    name: str,
    *,
    element: str | None = NOMINATED,
    guideword: str = "no-function",
    analysis: str | None = None,
    with_hazard: bool = False,
) -> str:
    store = staged.store
    produced_by = analysis or staged.analysis
    node_id = str(store.create_node(
        "failure-mode", name, failure_type=guideword, analysis_id=produced_by,
    ))
    if element is not None:
        store.register_arch_ref(node_id, element, "binds-to")
    if with_hazard:
        loss = str(store.create_node("loss", f"{name}: loss", analysis_id=produced_by))
        store.update_node(loss, attributes={"severity": "major"})
        hazard = str(store.create_node("hazard", f"{name}: hazard", analysis_id=produced_by))
        store.add_edge(node_id, hazard, "leads-to")
        store.add_edge(hazard, loss, "leads-to")
    return node_id


def _via_read_node(_staged: _Store, node_id: str) -> dict[str, Any] | None:
    answer = asyncio.run(mcp_assurance_read.call_tool("assurance_read_node", {"node_id": node_id}))
    report = answer.structured_content.get("factor_report")
    return report if isinstance(report, dict) else None


def _via_factors_tool(_staged: _Store, node_id: str) -> dict[str, Any] | None:
    answer = asyncio.run(
        mcp_assurance_read.call_tool("assurance_fmea_factors", {"node_id": node_id})
    ).structured_content
    return None if "error" in answer else answer


class _Context:
    def __init__(self, store: Any) -> None:
        self.store = store
        self.archive = None
        self.max_classification = "TLP:RED"

    def is_available(self) -> bool:
        return bool(self.store.is_unlocked())


def _via_rest(staged: _Store, node_id: str) -> dict[str, Any] | None:
    from src.infrastructure.rest.routers.assurance import _fmea_routes

    with (
        patch.object(_fmea_routes, "get_assurance_context", return_value=_Context(staged.store)),
        patch.object(_fmea_routes, "current_architecture_basis", _basis),
    ):
        client = TestClient(build_api_app(_fmea_routes.fmea_router), raise_server_exceptions=False)
        response = client.get(f"/api/assurance/nodes/{node_id}/factors")
    return response.json() if response.status_code == 200 else None


Read = Callable[[_Store, str], dict[str, Any] | None]
SURFACES = pytest.mark.parametrize(
    "read", [_via_read_node, _via_factors_tool, _via_rest], ids=["read_node", "factors_tool", "rest"],
)


def _report(read: Read, staged: _Store, node_id: str) -> dict[str, Any]:
    report = read(staged, node_id)
    assert report is not None, f"{read.__name__} reported nothing for failure mode {node_id}"
    assert report["failure_mode_id"] == node_id
    assert all(report["factors"][name]["basis_digest"] for name in ("severity", "detectability"))
    assert report["factors"]["occurrence"]["basis_digest"] == "", "occurrence rests on cited rows, not a digest"
    return report


@SURFACES
class TestEveryFailureModeHasAReport:
    def test_an_unbound_failure_mode(self, read: Read, staged: _Store) -> None:
        node_id = _failure_mode(staged, "Unbound", element=None)

        report = _report(read, staged, node_id)

        assert report["placement"] == "unbound"
        assert report["element_id"] is None

    def test_a_failure_mode_on_an_element_no_control_structure_names(
        self, read: Read, staged: _Store,
    ) -> None:
        node_id = _failure_mode(staged, "On an unnamed element", element=UNNAMED)

        report = _report(read, staged, node_id)

        assert report["placement"] == "not-nominated"
        assert report["element_id"] == UNNAMED

    def test_a_failure_mode_with_no_guideword(self, read: Read, staged: _Store) -> None:
        node_id = _failure_mode(staged, "Without a guideword", guideword="")

        report = _report(read, staged, node_id)

        assert report["placement"] == "no-guideword"

    def test_two_failure_modes_sharing_a_cell_each_report_their_own_factors(
        self, read: Read, staged: _Store,
    ) -> None:
        """One leads to a hazard and one does not, so their severities differ: a report found by
        picking the cell's failure mode would show one's factors under the other's id."""
        severe = _failure_mode(staged, "Stops under load", with_hazard=True)
        mild = _failure_mode(staged, "Stops at idle")

        severe_report = _report(read, staged, severe)
        mild_report = _report(read, staged, mild)

        assert severe_report["placement"] == mild_report["placement"] == "in-grid"
        assert severe_report["shares_cell_with"] == [mild]
        assert mild_report["shares_cell_with"] == [severe]
        assert severe_report["factors"]["severity"]["value"] == "major"
        assert mild_report["factors"]["severity"]["value"] is None

    def test_a_failure_mode_of_another_analysis_does_not_displace_it(
        self, read: Read, staged: _Store,
    ) -> None:
        mine = _failure_mode(staged, "Mine")
        _failure_mode(staged, "Theirs", analysis=staged.other_analysis)

        report = _report(read, staged, mine)

        assert report["placement"] == "in-grid"
        assert report["analysis_id"] == staged.analysis
        assert report["shares_cell_with"] == []


class TestWhatIsNotAFailureMode:
    def test_the_tool_refuses_another_kind_of_node(self, staged: _Store) -> None:
        answer = asyncio.run(mcp_assurance_read.call_tool(
            "assurance_fmea_factors", {"node_id": staged.analysis},
        )).structured_content

        assert answer["error"]["code"] == "not_a_failure_mode"

    def test_the_route_answers_the_404_the_write_answers(self, staged: _Store) -> None:
        from src.infrastructure.rest.routers.assurance import _fmea_routes

        with patch.object(_fmea_routes, "get_assurance_context", return_value=_Context(staged.store)):
            client = TestClient(build_api_app(_fmea_routes.fmea_router), raise_server_exceptions=False)
            response = client.get("/api/assurance/nodes/FMD@0000000000.none/factors")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "not_a_failure_mode"


class TestTheReadAgreesWithTheGrid:
    def test_the_digest_it_publishes_is_the_one_the_matrix_cell_carries(self, staged: _Store) -> None:
        node_id = _failure_mode(staged, "In the grid", with_hazard=True)
        report = _report(_via_factors_tool, staged, node_id)

        matrix = asyncio.run(mcp_assurance_read.call_tool(
            "assurance_fmea_matrix", {"analysis_id": staged.analysis, "detail": "full"},
        )).structured_content
        in_grid = [
            fm for row in matrix["rows"] for cell in row["cells"] for fm in cell["failure_modes"]
            if fm["node_id"] == node_id
        ]

        assert [fm["factors"] for fm in in_grid] == [report["factors"]]
