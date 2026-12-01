"""A listing row names a node; the batched record read describes several — over a REAL SQLCipher store.

`GET /api/assurance/nodes` answers rows (`node_listing.NODE_ROW_FIELDS` and the degrees), no longer
the whole record: the attributes, the text and the creation time were most of every row, and the only
reader of them across a list was the GRC wizard. It reads them through
`GET /api/assurance/node-records?node_id=…`, one request for a batch, exposure-filtered as the direct
read is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from src.application.assurance.node_listing import NODE_ROW_FIELDS, RECORDS_PER_READ
from src.infrastructure.rest.contracts.assurance_nodes import AssuranceNodeRow
from tests.support.api_app import build_api_app

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

_CONTEXTS = (
    "src.infrastructure.rest.routers.assurance._read.get_assurance_context",
    "src.infrastructure.rest.routers.assurance._node_records_routes.get_assurance_context",
)


class _RealContext:
    def __init__(self, store: Any, ceiling: str) -> None:
        self.store = store
        self.max_classification = ceiling

    def is_available(self) -> bool:
        return self.store.is_unlocked()


@pytest.fixture()
def seeded(tmp_path: Path):  # type: ignore[no-untyped-def]
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "records.db"
    provision_store(db_path)
    store = SQLCipherAssuranceStore(db_path)
    store.unlock()
    ids = {
        "risk": store.create_node(
            "risk", "Supplier outage", tlp="TLP:WHITE",
            attributes={"treatment": "mitigate", "likelihood": "high"}, content="A long account " * 40,
        ),
        "obligation": store.create_node("obligation", "Keep records", tlp="TLP:WHITE", attributes={"source": "GDPR"}),
        "red": store.create_node("risk", "RED RISK", tlp="TLP:RED", attributes={"treatment": "accept"}),
    }
    yield store, ids
    store.lock()


@pytest.fixture()
def client(seeded):  # type: ignore[no-untyped-def]
    from src.infrastructure.rest.routers.assurance.router import router

    store, _ids = seeded
    patches = [patch(path, return_value=_RealContext(store, "TLP:AMBER")) for path in _CONTEXTS]
    for started in patches:
        started.start()
    yield TestClient(build_api_app(router), raise_server_exceptions=False)
    for started in patches:
        started.stop()


class TestAListingRowNames:
    def test_a_row_carries_what_a_row_names_and_no_more(self, client: TestClient) -> None:
        rows = client.get("/api/assurance/nodes").json()["items"]

        assert rows
        assert all(set(row) == {*NODE_ROW_FIELDS, "conn_in", "conn_out"} for row in rows), rows[0]

    def test_the_contract_and_the_row_agree(self) -> None:
        """The row the use case builds and the DTO that documents it name the same fields."""
        assert set(AssuranceNodeRow.model_fields) == {*NODE_ROW_FIELDS, "conn_in", "conn_out"}


class TestTheBatchedRecordRead:
    def test_each_named_node_answers_its_whole_record_in_the_order_named(self, client: TestClient, seeded) -> None:  # type: ignore[no-untyped-def]
        _store, ids = seeded
        answered = client.get("/api/assurance/node-records", params={"node_id": [ids["obligation"], ids["risk"]]})

        assert answered.status_code == 200
        assert answered.headers["Cache-Control"] == "no-store"
        records = answered.json()["records"]
        assert [record["node_id"] for record in records] == [ids["obligation"], ids["risk"]]
        assert json.loads(records[1]["attributes_json"])["treatment"] == "mitigate"
        assert answered.json()["not_found"] == []

    def test_an_absent_and_an_above_ceiling_id_are_both_not_found(self, client: TestClient, seeded) -> None:  # type: ignore[no-untyped-def]
        _store, ids = seeded
        named = [ids["red"], "RSK@1.none", ids["risk"]]
        answered = client.get("/api/assurance/node-records", params={"node_id": named})

        body = answered.json()
        assert [record["node_id"] for record in body["records"]] == [ids["risk"]]
        assert body["not_found"] == [ids["red"], "RSK@1.none"]
        assert "RED RISK" not in answered.text

    def test_more_ids_than_one_read_takes_is_refused_naming_the_batch(self, client: TestClient) -> None:
        many = [f"RSK@1.n{index}" for index in range(RECORDS_PER_READ + 1)]
        answered = client.get("/api/assurance/node-records", params={"node_id": many})

        assert answered.status_code == 422
        assert str(RECORDS_PER_READ) in answered.text

    def test_a_locked_store_is_423(self, client: TestClient, seeded) -> None:  # type: ignore[no-untyped-def]
        store, ids = seeded
        store.lock()
        try:
            assert client.get("/api/assurance/node-records", params={"node_id": [ids["risk"]]}).status_code == 423
        finally:
            store.unlock()
