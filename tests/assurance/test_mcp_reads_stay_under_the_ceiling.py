"""Two MCP assurance reads answer only what the reader's classification ceiling admits.

Regression for two disclosures the REST surface never had: `assurance_verify` ran the checks over
the whole store and answered every finding to any ceiling, and `assurance_list_edges` answered an
edge whose far end is held back above the ceiling — naming that node's id to a reader who may not
see it. Both drive the registered tool functions over a real, unlocked store, so the parameters
and the exposure rule actually wired in are what is under test.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.application.assurance.fmea_architecture import ArchitectureBasis

mcp_server = pytest.importorskip("mcp.server.mcpserver", reason="mcp package not installed")

_SECRET_NAME = "SECRET CONSTRAINT NAME"


class _Context:
    """The assurance context the read tools close over, around a store the test owns."""

    def __init__(self, store: Any, ceiling: str) -> None:
        self._store = store
        self.max_classification = ceiling

    @property
    def store(self) -> Any:
        return self._store

    def is_available(self) -> bool:
        return True

    def locked_response(self) -> dict[str, object]:
        return {"error": "assurance_store_locked"}


def _tool(name: str, store: Any, ceiling: str, monkeypatch: pytest.MonkeyPatch) -> Any:
    from src.infrastructure.assurance import architecture_basis
    from src.infrastructure.mcp.assurance_mcp import context as ctx_module
    from src.infrastructure.mcp.assurance_mcp import read_tools

    monkeypatch.setattr(ctx_module, "_CTX", _Context(store, ceiling))
    # No architecture model in this process: the checks answer over the store alone.
    monkeypatch.setattr(read_tools, "current_architecture_basis", ArchitectureBasis)
    monkeypatch.setattr(architecture_basis, "shared_artifact_lookup", lambda: None)
    server = mcp_server.MCPServer("assurance-read-under-test")
    read_tools.register_read_tools(server)
    return server._tool_manager._tools[name].fn  # noqa: SLF001


def test_verify_answers_no_finding_about_a_node_above_the_ceiling(
    unlocked_store: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A safety constraint with no owner is an E502 finding, about the constraint itself.
    secret_id = unlocked_store.create_node(
        "assurance-constraint", _SECRET_NAME, concern_class="safety", tlp="TLP:RED",
    )
    verify = _tool("assurance_verify", unlocked_store, "TLP:AMBER", monkeypatch)

    answer = verify(limit=200)

    assert secret_id not in str(answer)
    assert _SECRET_NAME not in str(answer)
    assert answer["total"] == len(answer["items"])
    assert answer["error_count"] == sum(1 for item in answer["items"] if item["severity"] == "error")


def test_verify_still_answers_the_finding_to_a_reader_who_may_see_it(
    unlocked_store: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_id = unlocked_store.create_node(
        "assurance-constraint", _SECRET_NAME, concern_class="safety", tlp="TLP:RED",
    )
    verify = _tool("assurance_verify", unlocked_store, "TLP:RED", monkeypatch)

    answer = verify(limit=200)

    assert any(item["node_id"] == secret_id and item["code"] == "E502" for item in answer["items"])


def test_list_edges_hides_an_edge_to_a_node_above_the_ceiling(
    unlocked_store: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    hazard = unlocked_store.create_node("hazard", "Visible Hazard", tlp="TLP:GREEN")
    visible_loss = unlocked_store.create_node("loss", "Visible Loss", tlp="TLP:GREEN")
    secret_loss = unlocked_store.create_node("loss", _SECRET_NAME, tlp="TLP:RED")
    unlocked_store.add_edge(hazard, visible_loss, "leads-to")
    unlocked_store.add_edge(hazard, secret_loss, "leads-to")
    list_edges = _tool("assurance_list_edges", unlocked_store, "TLP:AMBER", monkeypatch)

    answer = list_edges(source_id=hazard)

    assert secret_loss not in str(answer)
    assert [(row["source_id"], row["target_id"]) for row in answer["items"]] == [(hazard, visible_loss)]
    assert answer["total"] == 1


def test_list_edges_answers_the_edge_to_a_reader_who_may_see_both_ends(
    unlocked_store: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    hazard = unlocked_store.create_node("hazard", "Visible Hazard", tlp="TLP:GREEN")
    secret_loss = unlocked_store.create_node("loss", _SECRET_NAME, tlp="TLP:RED")
    unlocked_store.add_edge(hazard, secret_loss, "leads-to")
    list_edges = _tool("assurance_list_edges", unlocked_store, "TLP:RED", monkeypatch)

    answer = list_edges(source_id=hazard)

    assert [row["target_id"] for row in answer["items"]] == [secret_loss]
