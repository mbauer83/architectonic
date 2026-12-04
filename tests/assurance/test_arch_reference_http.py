"""Removing an architecture reference and re-targeting references over HTTP.

The use cases are proved in `test_arch_reference_changes`; what is held here is the address, the status
and the body each answers with — and that the body is the contract the route documents.

The store is the PocketBase adapter over the shared in-memory stub: nothing is opened or written.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

httpx = pytest.importorskip("httpx")
from starlette.testclient import TestClient  # noqa: E402

from src.infrastructure.rest.contracts.assurance_queries import (  # noqa: E402
    AssuranceArchRefsRetargetedResponse,
)
from src.infrastructure.rest.routers.assurance import _archive_routes  # noqa: E402
from tests.support.api_app import build_api_app  # noqa: E402
from tests.support.assurance_backends import pocketbase_store  # noqa: E402

_REPLACED = "APP@1712870400.abc123"
_SURVIVOR = "APP@1712870401.def456"
_ABSENT = "APP@1712870403.qqq000"
_DIAGRAM_NODE = "GSN@1712870404.ggg111#nodes/G1"


class _Archive:
    def __init__(self) -> None:
        self.operations: list[str] = []

    def append(self, operation: str, **_fields: object) -> dict[str, Any]:
        self.operations.append(operation)
        return {"operation": operation}


class _Model:
    def get_entity(self, artifact_id: str) -> Any:
        found = artifact_id == _SURVIVOR
        return SimpleNamespace(artifact_type="application-component", extra={}) if found else None


@pytest.fixture()
def store(tmp_path: Path) -> Iterator[Any]:
    """The adapter that holds any id a reference can carry, over the shared in-memory stub."""
    yield from pocketbase_store(tmp_path)


@pytest.fixture()
def archive() -> _Archive:
    return _Archive()


@pytest.fixture()
def client(
    store: Any, archive: _Archive, monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    from src.infrastructure.rest.routers.assurance.router import router

    ctx = SimpleNamespace(store=store, archive=archive, max_classification="TLP:RED")
    monkeypatch.setattr(_archive_routes, "get_assurance_context", lambda: ctx)
    monkeypatch.setattr(_archive_routes, "shared_artifact_lookup", lambda: _Model())
    return TestClient(build_api_app(router), raise_server_exceptions=False)


def _bound(store: Any, artifact_id: str = _REPLACED, name: str = "Bridge") -> str:
    node = str(store.create_node("control-structure-node", name, tlp="TLP:GREEN"))
    store.register_arch_ref(node, artifact_id, "binds-to")
    return node


def _held(store: Any) -> set[tuple[str, str]]:
    return {(str(ref["assurance_node_id"]), str(ref["arch_artifact_id"])) for ref in store.list_arch_refs()}


def _reference(node: str, artifact_id: str = _REPLACED) -> dict[str, str]:
    return {"assurance_node_id": node, "arch_artifact_id": artifact_id, "ref_type": "binds-to"}


class TestRemovingAReference:
    def test_it_answers_204_with_no_body_and_the_reference_is_gone(
        self, client: TestClient, store: Any, archive: _Archive,
    ) -> None:
        node = _bound(store)

        answer = client.delete("/api/assurance/arch-refs", params=_reference(node))

        assert (answer.status_code, answer.content) == (204, b"")
        assert answer.headers.get("cache-control") == "no-store"
        assert _held(store) == set()
        assert archive.operations == ["REMOVE_ARCH_REF"]

    def test_a_reference_whose_id_is_not_one_path_segment_is_addressed_like_any_other(
        self, client: TestClient, store: Any,
    ) -> None:
        """Why the three values travel in the query: this id could not be a path segment."""
        node = _bound(store)
        store.register_arch_ref(node, _DIAGRAM_NODE, "binds-to")

        answer = client.delete("/api/assurance/arch-refs", params=_reference(node, _DIAGRAM_NODE))

        assert answer.status_code == 204
        assert _held(store) == {(node, _REPLACED)}

    def test_a_reference_the_node_does_not_hold_is_404_and_names_nothing(
        self, client: TestClient, store: Any, archive: _Archive,
    ) -> None:
        node = _bound(store)

        answer = client.delete("/api/assurance/arch-refs", params=_reference(node, _ABSENT))

        assert answer.status_code == 404
        assert answer.json()["detail"]["code"] == "not_found"
        assert _ABSENT not in answer.text
        assert _held(store) == {(node, _REPLACED)}
        assert archive.operations == []

    def test_a_node_that_does_not_exist_is_the_same_404(self, client: TestClient) -> None:
        answer = client.delete("/api/assurance/arch-refs", params=_reference("CSN@none"))

        assert answer.status_code == 404
        assert answer.json()["detail"]["code"] == "not_found"

    def test_a_reference_named_by_fewer_than_its_three_values_is_refused(
        self, client: TestClient, store: Any,
    ) -> None:
        """Without this the collection address would read as "remove every reference of the node"."""
        node = _bound(store)

        answer = client.delete("/api/assurance/arch-refs", params={"assurance_node_id": node})

        assert answer.status_code == 422
        assert _held(store) == {(node, _REPLACED)}


class TestRetargetingReferences:
    def test_the_default_is_a_dry_run_that_lists_what_would_move(
        self, client: TestClient, store: Any, archive: _Archive,
    ) -> None:
        node = _bound(store)

        answer = client.post(
            "/api/assurance/arch-refs/retarget",
            json={"from_arch_artifact_id": _REPLACED, "to_arch_artifact_id": _SURVIVOR},
        )

        assert answer.status_code == 200
        assert answer.headers.get("cache-control") == "no-store"
        body = AssuranceArchRefsRetargetedResponse.model_validate(answer.json())
        assert body.dry_run is True
        assert [(move.assurance_node_id, move.outcome) for move in body.moved] == [(node, "moved")]
        assert _held(store) == {(node, _REPLACED)}
        assert archive.operations == []

    def test_asked_to_it_moves_them_and_answers_the_stored_keys(
        self, client: TestClient, store: Any, archive: _Archive,
    ) -> None:
        node, other = _bound(store), _bound(store, name="Failure")

        answer = client.post("/api/assurance/arch-refs/retarget", json={
            "from_arch_artifact_id": f"{_REPLACED}.the-slug-it-had",
            "to_arch_artifact_id": f"{_SURVIVOR}.the-surviving-bridge", "dry_run": False,
        })

        assert answer.status_code == 200
        body = AssuranceArchRefsRetargetedResponse.model_validate(answer.json())
        assert (body.from_arch_artifact_id, body.to_arch_artifact_id) == (_REPLACED, _SURVIVOR)
        assert (body.moved_count, body.dry_run, body.visibility_limited) == (2, False, False)
        assert _held(store) == {(node, _SURVIVOR), (other, _SURVIVOR)}
        assert archive.operations.count("REMOVE_ARCH_REF") == 2

    def test_a_target_that_is_not_in_the_model_is_422_on_its_field(
        self, client: TestClient, store: Any,
    ) -> None:
        node = _bound(store)

        answer = client.post("/api/assurance/arch-refs/retarget", json={
            "from_arch_artifact_id": _REPLACED, "to_arch_artifact_id": _ABSENT, "dry_run": False,
        })

        assert answer.status_code == 422
        detail = answer.json()["detail"]
        assert detail["code"] == "validation_error"
        assert [error["field"] for error in detail["details"]["field_errors"]] == ["to_arch_artifact_id"]
        assert _held(store) == {(node, _REPLACED)}

    def test_a_field_the_operation_does_not_take_is_refused(self, client: TestClient) -> None:
        answer = client.post("/api/assurance/arch-refs/retarget", json={
            "from_arch_artifact_id": _REPLACED, "to_arch_artifact_id": _SURVIVOR, "ref_type": "binds-to",
        })

        assert answer.status_code == 422


@pytest.mark.parametrize(("method", "url", "arguments"), [
    ("DELETE", "/api/assurance/arch-refs", {"params": _reference("CSN@1")}),
    ("POST", "/api/assurance/arch-refs/retarget", {
        "json": {"from_arch_artifact_id": _REPLACED, "to_arch_artifact_id": _SURVIVOR},
    }),
])
def test_a_locked_store_answers_423(
    client: TestClient, store: Any, method: str, url: str, arguments: dict[str, Any],
) -> None:
    store.lock()

    answer = client.request(method, url, **arguments)

    assert answer.status_code == 423
    assert answer.json()["detail"]["code"] == "assurance_store_locked"
    assert answer.headers.get("cache-control") == "no-store"
