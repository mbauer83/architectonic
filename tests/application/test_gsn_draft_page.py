"""The drafted GSN argument as a page: elements paged, the shared strategy sentence stated once."""

from __future__ import annotations

from src.application.verification.case_draft import draft_gsn
from src.application.verification.gsn_draft_page import gsn_draft_page
from src.domain.paging import PageRequest
from tests.support.exposed_graphs import graph_of


def _graph(hazards: int) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    nodes: list[dict[str, object]] = [{"node_id": "LSS@1", "node_type": "loss", "name": "Loss"}]
    edges: list[dict[str, object]] = []
    for i in range(hazards):
        nodes.append({"node_id": f"HAZ@{i:02d}", "node_type": "hazard", "name": f"Hazard {i}"})
        edges.append({"edge_id": f"E{i}", "source_id": f"HAZ@{i:02d}", "target_id": "LSS@1", "conn_type": "leads-to"})
    return nodes, edges


def test_walking_the_pages_visits_every_element_once() -> None:
    draft = draft_gsn(graph_of(*_graph(9)))
    seen: list[str] = []
    cursor: str | None = None
    while True:
        page = gsn_draft_page(draft, PageRequest(limit=4, cursor=cursor))
        seen.extend(str(element["node_id"]) for element in page["items"])  # type: ignore[union-attr]
        cursor = page["next_cursor"]  # type: ignore[assignment]
        if cursor is None:
            break

    assert len(seen) == len(set(seen)) == page["total"] == 18  # a goal and a strategy per hazard


def test_the_shared_strategy_sentence_is_stated_once_and_no_strategy_repeats_it() -> None:
    page = gsn_draft_page(draft_gsn(graph_of(*_graph(3))), PageRequest())

    assert page["strategy_description"]
    assert all("description" not in element for element in page["items"] if element["gsn_type"] == "strategy")  # type: ignore[union-attr]
    assert page["gap_counts"] == {"constraints_without_evidence": 0, "hazards_without_constraints": 3}
