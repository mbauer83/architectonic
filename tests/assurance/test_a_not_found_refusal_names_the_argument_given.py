"""An assurance refusal for something missing names the argument the caller gave it in.

`not_found` carries a `path`: the input a caller corrects. Every mutation answered `node_id` — for a
missing edge (`edge_id`), a missing end of an edge (`source_id`), a missing holder of a reference
(`assurance_node_id`) — and every group refusal answered `analysis_id` for `group_id`: a path to an
argument the tool does not take, and a message ("No node id …") about the wrong kind of thing. Met by
holding every registered tool's refusals to its own input schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_write
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.mcp_client_session import answer_as_a_client

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

_MISSING = "XYZ@1700000000.nOnE00"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with serving_the_store_at(tmp_path / "store.db", monkeypatch) as opened:
        yield opened


def _path(tool: str, **arguments: object) -> str:
    answer = answer_as_a_client(mcp_assurance_write, tool, **arguments)
    assert answer["error"]["code"] == "not_found", answer
    return str(answer["error"]["path"])


def test_a_missing_edge_is_named_by_its_edge_id(store: Any) -> None:
    assert _path("assurance_delete_edge", edge_id=_MISSING) == "edge_id"


def test_a_missing_group_is_named_by_its_group_id(store: Any) -> None:
    assert _path("assurance_delete_group", group_id=_MISSING) == "group_id"


def test_a_missing_end_of_an_edge_is_named_by_the_end_given(store: Any) -> None:
    analysis = str(store.create_analysis("Edges", "STPA", tlp="TLP:WHITE"))
    present = str(store.create_node("hazard", "Present", analysis_id=analysis))

    assert _path("assurance_add_edge", source_id=present, target_id=_MISSING, conn_type="relates-to") == "target_id"


def test_a_missing_holder_of_a_reference_is_named_by_its_own_argument(store: Any) -> None:
    assert _path(
        "assurance_register_arch_ref", assurance_node_id=_MISSING, arch_artifact_id="APP@1.x", ref_type="binds-to",
    ) == "assurance_node_id"


def test_a_missing_node_is_still_named_node_id(store: Any) -> None:
    assert _path("assurance_delete_node", node_id=_MISSING) == "node_id"


def test_a_missing_analysis_asked_for_by_id_is_named_analysis_id(store: Any) -> None:
    from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read  # noqa: PLC0415

    answer = answer_as_a_client(mcp_assurance_read, "assurance_list_analyses", analysis_id=_MISSING)

    assert answer["error"]["path"] == "analysis_id", answer


def test_a_factor_set_on_a_missing_node_is_refused_not_crashed(store: Any) -> None:
    """The FMEA write keeps its own envelope; it answers a refusal, not "Error executing tool"."""
    answer = answer_as_a_client(
        mcp_assurance_write, "assurance_set_fmea_factor", node_id=_MISSING, factor="severity", value="5",
        justification="Probed.",
    )

    assert isinstance(answer["error"], dict) and answer["error"]["code"] != "internal_error", answer
