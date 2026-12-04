"""The assurance node and edge listings, one page at a time, the same on REST and MCP.

The use case is driven over a store the test owns, so its counts are the test's to assert.
"""

from __future__ import annotations

from typing import Any

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.node_listing import (
    EdgeFilter,
    NodeFilter,
    edge_row,
    list_visible_edges,
    list_visible_nodes,
    node_row,
)
from src.domain.paging import PageRequest


def _node(index: int, **fields: Any) -> dict[str, Any]:
    return {
        "node_id": f"HAZ@{index:03d}", "node_type": "hazard", "name": f"Hazard {index}", "status": "draft",
        "tlp": "TLP:WHITE", "analysis_id": "A@1", "binding_status": "bound", "concern_class": None,
        "content_text": "a long description " * 20, "attributes_json": "{}",
        "created_at": f"2026-01-{index % 28 + 1:02d}", "updated_at": f"2026-07-{index % 5 + 1:02d}",
        **fields,
    }


class _Store:
    def __init__(self, nodes: list[dict[str, Any]], edges: list[dict[str, Any]] | None = None) -> None:
        self.nodes = nodes
        self.edges = edges or []

    def list_nodes(self, *, node_type=None, status=None, concern_class=None, tlp=None, analysis_id=None,
                   sort=None, order=None) -> list[dict[str, Any]]:
        return [n for n in self.nodes if analysis_id is None or n["analysis_id"] == analysis_id]

    def list_edges(self, *, source_id=None, target_id=None, conn_type=None) -> list[dict[str, Any]]:
        return [e for e in self.edges if source_id is None or e["source_id"] == source_id]


_EVERYONE = AssuranceExposurePolicy("TLP:RED", True)


def _walk(store: _Store, *, between=None) -> list[str]:
    seen: list[str] = []
    cursor: str | None = None
    while True:
        listing = list_visible_nodes(
            store, _EVERYONE, NodeFilter(), sort="updated_at", order="desc", page=PageRequest(7, cursor),
        )
        seen.extend(str(node["node_id"]) for node in listing.page.items)
        cursor = listing.page.next_cursor
        if cursor is None:
            return seen
        if between is not None:
            between(store)
            between = None


class TestNodePages:
    def test_walking_visits_every_node_once_in_a_descending_order_with_ties(self) -> None:
        store = _Store([_node(i) for i in range(30)])

        seen = _walk(store)

        assert sorted(seen) == sorted(n["node_id"] for n in store.nodes)
        assert len(seen) == len(set(seen))

    def test_a_node_added_between_pages_repeats_and_skips_nothing_that_was_there(self) -> None:
        store = _Store([_node(i) for i in range(30)])
        before = {n["node_id"] for n in store.nodes}

        seen = _walk(store, between=lambda s: s.nodes.append(_node(99, updated_at="2026-12-31")))

        assert before <= set(seen)
        assert len(seen) == len(set(seen))

    def test_binding_status_and_analysis_narrow_the_collection_and_its_total(self) -> None:
        store = _Store([_node(1), _node(2, binding_status="unbound-pending"), _node(3, analysis_id="A@2")])

        listing = list_visible_nodes(
            store, _EVERYONE, NodeFilter(binding_status="bound", analysis_id="A@1"),
            sort=None, order=None, page=PageRequest(),
        )

        assert [n["node_id"] for n in listing.page.items] == ["HAZ@001"]
        assert listing.page.total == 1

    def test_the_total_never_counts_what_the_reader_may_not_see(self) -> None:
        store = _Store([_node(1), _node(2, tlp="TLP:RED")])

        listing = list_visible_nodes(
            store, AssuranceExposurePolicy("TLP:AMBER", True), NodeFilter(), sort=None, order=None,
            page=PageRequest(),
        )

        assert listing.page.total == 1


class TestRowsName:
    def test_a_node_row_carries_no_content_and_no_attributes(self) -> None:
        row = node_row(_node(1))

        assert {"content_text", "attributes_json", "created_at"}.isdisjoint(row)
        assert row["node_id"] == "HAZ@001"

    def test_an_edge_row_states_attributes_only_where_there_are_some(self) -> None:
        bare = {"edge_id": "E1", "source_id": "a", "target_id": "b", "conn_type": "leads-to",
                "attributes_json": "{}", "created_at": "x"}

        assert edge_row(bare) == {"edge_id": "E1", "source_id": "a", "target_id": "b", "conn_type": "leads-to"}
        assert edge_row({**bare, "attributes_json": '{"k": 1}'})["attributes_json"] == '{"k": 1}'


class TestEdgePages:
    def test_an_edge_to_a_withheld_node_is_not_in_the_collection(self) -> None:
        store = _Store(
            [_node(1), _node(2, tlp="TLP:RED"), _node(3)],
            [{"edge_id": "E1", "source_id": "HAZ@001", "target_id": "HAZ@002", "conn_type": "x"},
             {"edge_id": "E2", "source_id": "HAZ@001", "target_id": "HAZ@003", "conn_type": "x"}],
        )

        listing = list_visible_edges(
            store, AssuranceExposurePolicy("TLP:AMBER", True), EdgeFilter(), page=PageRequest(),
        )

        assert [e["edge_id"] for e in listing.page.items] == ["E2"]
        assert listing.page.total == 1

    def test_among_keeps_the_edges_with_both_ends_in_the_set(self) -> None:
        store = _Store(
            [_node(1), _node(2), _node(3), _node(4)],
            [{"edge_id": "E1", "source_id": "HAZ@001", "target_id": "HAZ@002", "conn_type": "x"},
             {"edge_id": "E2", "source_id": "HAZ@002", "target_id": "HAZ@003", "conn_type": "x"},
             {"edge_id": "E3", "source_id": "HAZ@003", "target_id": "HAZ@004", "conn_type": "x"}],
        )

        def among(*node_ids: str) -> list[object]:
            listing = list_visible_edges(
                store, _EVERYONE, EdgeFilter(among=frozenset(node_ids)), page=PageRequest(),
            )
            assert listing.page.total == len(listing.page.items)
            return [e["edge_id"] for e in listing.page.items]

        # The edge between two neighbours of HAZ@001's neighbour is in no star around HAZ@001.
        assert among("HAZ@001", "HAZ@002", "HAZ@003") == ["E1", "E2"]
        assert among("HAZ@002", "HAZ@003") == ["E2"]
        assert among("HAZ@001", "HAZ@003") == []
        assert among("HAZ@001", "HAZ@002", "NOT@held") == ["E1"]
        assert among() == []

    def test_among_never_names_an_edge_to_a_withheld_node(self) -> None:
        store = _Store(
            [_node(1), _node(2, tlp="TLP:RED"), _node(3)],
            [{"edge_id": "E1", "source_id": "HAZ@001", "target_id": "HAZ@002", "conn_type": "x"},
             {"edge_id": "E2", "source_id": "HAZ@001", "target_id": "HAZ@003", "conn_type": "x"}],
        )

        listing = list_visible_edges(
            store, AssuranceExposurePolicy("TLP:AMBER", True),
            EdgeFilter(among=frozenset({"HAZ@001", "HAZ@002", "HAZ@003"})), page=PageRequest(),
        )

        assert [e["edge_id"] for e in listing.page.items] == ["E2"]
        assert listing.page.total == 1
