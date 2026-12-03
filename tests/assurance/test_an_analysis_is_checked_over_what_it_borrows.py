"""One analysis is checked over what it authored and what it borrowed, and held to account for its own.

A node drawn into an analysis that did not author it (`add_analysis_member`) is in front of that
analysis: a UCA may concern a control action another analysis identified. The per-analysis checks read
a graph of the authored nodes only, and an edge with an end outside it was dropped, so the UCA was
reported as concerning no control action while the same check over the whole store found no gap.

The graph of one analysis is now its working set — authored and participating nodes the reader may
see — and the method checks ask their questions of the authored ones: a borrowed node's own gaps are
its author's.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from src.application.assurance.exposed_graph import exposed_graph
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.verification.stpa_complete import run_stpa_complete
from src.domain.assurance.classification import TLP_GREEN
from tests.support.exposed_graphs import whole_graph

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")


@dataclass(frozen=True)
class _Analyses:
    store: Any
    lender: str
    borrower: str
    control_action: str
    uca: str


@pytest.fixture()
def analyses(tmp_path: Path) -> Iterator[_Analyses]:
    """A borrower whose one UCA is complete, but for concerning a control action the lender authored."""
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "borrowing.db"
    provision_store(db_path)
    store = SQLCipherAssuranceStore(db_path)
    store.unlock()
    lender = str(store.create_analysis("Control structure", "STPA", tlp="TLP:WHITE"))
    borrower = str(store.create_analysis("A later change", "STPA", tlp="TLP:WHITE"))
    control_action = str(store.create_node("control-action", "Open the valve", analysis_id=lender))
    loss = str(store.create_node("loss", "Product is lost", analysis_id=borrower))
    hazard = str(store.create_node("hazard", "Valve open while empty", analysis_id=borrower))
    uca = str(store.create_node("unsafe-control-action", "Opened while empty", analysis_id=borrower))
    constraint = str(store.create_node("assurance-constraint", "Never open while empty", analysis_id=borrower))
    store.add_edge(hazard, loss, "leads-to")
    store.add_edge(uca, hazard, "leads-to")
    store.add_edge(uca, constraint, "derives")
    store.add_edge(uca, control_action, "concerns")
    yield _Analyses(store, lender, borrower, control_action, uca)
    store.lock()


def _gaps(report: dict[str, Any], check: str) -> list[str]:
    return [gap["node_id"] for gap in report["checks"][check]["gaps"]]


def test_the_fixture_is_complete_over_the_whole_store(analyses: _Analyses) -> None:
    assert run_stpa_complete(whole_graph(analyses.store))["passed"] is True


def test_an_edge_to_a_node_the_analysis_only_authored_elsewhere_is_not_its_own(analyses: _Analyses) -> None:
    """Not drawn in, the control action is another analysis's: the borrower's graph ends before it."""
    report = run_stpa_complete(whole_graph(analyses.store, analysis_id=analyses.borrower))

    assert _gaps(report, "uca_concerns_control_action") == [analyses.uca]


def test_a_participant_is_part_of_the_graph_the_analysis_is_checked_over(analyses: _Analyses) -> None:
    analyses.store.add_analysis_member(analyses.borrower, analyses.control_action)

    graph = whole_graph(analyses.store, analysis_id=analyses.borrower)
    report = run_stpa_complete(graph)

    assert analyses.control_action in {str(node["node_id"]) for node in graph.nodes}
    assert report["passed"] is True, report["summary"]


def test_a_borrowed_node_s_own_gaps_are_its_author_s(analyses: _Analyses) -> None:
    """The lender's unfinished UCA, drawn in, is not a gap of the borrower."""
    unfinished = str(analyses.store.create_node(
        "unsafe-control-action", "Not yet analysed", analysis_id=analyses.lender,
    ))
    analyses.store.add_analysis_member(analyses.borrower, analyses.control_action)
    analyses.store.add_analysis_member(analyses.borrower, unfinished)

    borrower = run_stpa_complete(whole_graph(analyses.store, analysis_id=analyses.borrower))
    lender = run_stpa_complete(whole_graph(analyses.store, analysis_id=analyses.lender))

    assert borrower["passed"] is True, borrower["summary"]
    assert unfinished in _gaps(lender, "uca_concerns_control_action")


def test_a_participant_the_reader_may_not_see_stays_unseen(analyses: _Analyses) -> None:
    analyses.store.update_node(analyses.control_action, tlp="TLP:RED")
    analyses.store.add_analysis_member(analyses.borrower, analyses.control_action)

    graph = exposed_graph(
        analyses.store, AssuranceExposurePolicy(TLP_GREEN, True), analysis_id=analyses.borrower,
    )

    assert analyses.control_action not in {str(node["node_id"]) for node in graph.nodes}
    assert not [edge for edge in graph.edges if analyses.control_action in (edge["source_id"], edge["target_id"])]
    assert graph.visibility_limited is True
    assert _gaps(run_stpa_complete(graph), "uca_concerns_control_action") == [analyses.uca]
