"""The assurance nodes that reference one architecture artifact, listed the same on REST and MCP.

REST answered this only inside the entity page's lens, with the matching spelled in the router, and MCP
could not ask it at all: an agent holding an element's id had to read every node's references to learn
which findings concern it. The node listing both transports share now narrows by the artifact, with the
id read as the element it names, so the slugged id, the stable id and a proxy's id all find the same nodes.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.application.assurance.element_identity import AS_GIVEN, ElementIdentity
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.node_listing import NodeFilter, list_visible_nodes
from src.domain.paging import PageRequest
from tests.assurance.test_assurance_http_read import _FakeContext, _FakeStore, _make_client
from tests.support.assurance_records import node_record

mcp_server = pytest.importorskip("mcp.server.mcpserver", reason="mcp package not installed")

_ELEMENT = "APP@1700000001.AbCdEf"
_OTHER = "APP@1700000002.GhIjKl"
_PROXY = "GAR@1700000003.MnOpQr"

_NODES = [
    node_record(node_id="HAZ@about", node_type="hazard", name="About the element", tlp="TLP:GREEN"),
    node_record(node_id="HAZ@secret", node_type="hazard", name="SECRET ABOUT IT", tlp="TLP:RED"),
    node_record(node_id="HAZ@elsewhere", node_type="hazard", name="About another", tlp="TLP:GREEN"),
    node_record(node_id="HAZ@unbound", node_type="hazard", name="About nothing", tlp="TLP:GREEN"),
]
_REFS = [
    {"assurance_node_id": "HAZ@about", "arch_artifact_id": f"{_ELEMENT}.order-service"},
    {"assurance_node_id": "HAZ@secret", "arch_artifact_id": _ELEMENT},
    {"assurance_node_id": "HAZ@elsewhere", "arch_artifact_id": _OTHER},
]


class _Store(_FakeStore):
    def __init__(self) -> None:
        super().__init__(unlocked=True, nodes=[dict(node) for node in _NODES])
        self.reference_reads = 0

    def list_arch_refs(self, *, assurance_node_id=None, arch_artifact_id=None):  # type: ignore[no-untyped-def]
        self.reference_reads += 1
        return [dict(ref) for ref in _REFS]


def _listed(store: _Store, ceiling: str, artifact: str | None, identity: ElementIdentity = AS_GIVEN) -> list[str]:
    listing = list_visible_nodes(
        store, AssuranceExposurePolicy(ceiling, True), NodeFilter(arch_artifact_id=artifact),  # type: ignore[arg-type]
        sort="name", order="asc", page=PageRequest(10, None), read_identity=lambda: identity,
    )
    assert listing.page.total == len(listing.page.items)
    return [str(node["node_id"]) for node in listing.page.items]


def test_the_listing_keeps_the_nodes_that_reference_the_artifact_however_its_id_is_spelled() -> None:
    assert _listed(_Store(), "TLP:RED", _ELEMENT) == ["HAZ@about", "HAZ@secret"]
    assert _listed(_Store(), "TLP:RED", f"{_ELEMENT}.renamed-since") == ["HAZ@about", "HAZ@secret"]
    assert _listed(_Store(), "TLP:RED", _OTHER) == ["HAZ@elsewhere"]


def test_a_proxys_id_finds_what_references_the_element_it_stands_for() -> None:
    identity = ElementIdentity({_PROXY: _ELEMENT})

    assert _listed(_Store(), "TLP:RED", _PROXY, identity) == ["HAZ@about", "HAZ@secret"]
    assert _listed(_Store(), "TLP:RED", _PROXY) == [], "without the model's identity a proxy is its own element"


def test_a_withheld_node_is_neither_listed_nor_counted() -> None:
    assert _listed(_Store(), "TLP:GREEN", _ELEMENT) == ["HAZ@about"]


def test_a_listing_about_no_artifact_reads_neither_the_references_nor_the_model() -> None:
    store = _Store()

    def unread() -> ElementIdentity:
        raise AssertionError("the model was read for a listing that names no artifact")

    listing = list_visible_nodes(
        store, AssuranceExposurePolicy("TLP:RED", True), NodeFilter(),  # type: ignore[arg-type]
        sort="name", order="asc", page=PageRequest(10, None), read_identity=unread,
    )

    assert listing.page.total == len(_NODES) and store.reference_reads == 0


_BASIS = ArchitectureBasis(identity=ElementIdentity({_PROXY: _ELEMENT}))


def test_the_rest_listing_takes_the_artifact(monkeypatch: Any) -> None:
    from src.infrastructure.rest.routers.assurance import _read

    monkeypatch.setattr(_read, "current_architecture_basis", lambda: _BASIS)
    client = _make_client(_FakeContext(_Store(), ceiling="TLP:GREEN"))
    try:
        body = client.get("/api/assurance/nodes", params={"arch_artifact_id": _PROXY}).json()
        lens = client.get(f"/api/assurance/arch-artifacts/{_PROXY}/lens").json()
    finally:
        client._ctx_patch.stop()  # type: ignore[attr-defined]

    assert [row["node_id"] for row in body["items"]] == ["HAZ@about"] and body["total"] == 1
    assert [node["node_id"] for node in lens["nodes"]] == ["HAZ@about"], "the lens and the listing disagree"


def test_the_mcp_tool_takes_the_artifact(monkeypatch: Any) -> None:
    from src.infrastructure.mcp.assurance_mcp import context as ctx_module
    from src.infrastructure.mcp.assurance_mcp import node_list_tools

    monkeypatch.setattr(ctx_module, "_CTX", _FakeContext(_Store(), ceiling="TLP:GREEN"))
    monkeypatch.setattr(node_list_tools, "current_architecture_basis", lambda: _BASIS)
    server = mcp_server.MCPServer("assurance-read-under-test")
    node_list_tools.register_node_list_tools(server)
    list_nodes = server._tool_manager._tools["assurance_list_nodes"].fn  # noqa: SLF001

    answer = list_nodes(arch_artifact_id=_PROXY)

    assert [row["node_id"] for row in answer["items"]] == ["HAZ@about"] and answer["total"] == 1
    assert len(list_nodes()["items"]) == 3
