"""`assurance_remove_arch_ref` and `assurance_retarget_arch_refs`, as the assurance write server serves them.

Driven through `call_tool`, so the served argument schema and the answer envelope are part of what is
under test. The use cases are proved in `test_arch_reference_changes`.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_write
from tests.support.assurance_store_template import serving_the_store_at

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

_REPLACED = "APP@1712870400.abc123"
_SURVIVOR = "APP@1712870401.def456"
_ABSENT = "APP@1712870403.qqq000"


class _Model:
    def get_entity(self, artifact_id: str) -> Any:
        found = artifact_id == _SURVIVOR
        return SimpleNamespace(artifact_type="application-component", extra={}) if found else None


@pytest.fixture()
def staged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Any, Any]]:
    from src.infrastructure.assurance._archive import SQLCipherAssuranceArchive
    from src.infrastructure.mcp.assurance_mcp import baseline_write_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        log = SQLCipherAssuranceArchive(opened._thread_conn_or_none)  # noqa: SLF001
        bundle = SimpleNamespace(
            store=opened, archive=log, snapshot_store=None, vex_store=None,
            store_backend="sqlcipher", signals_backend="sqlcipher", archive_backend="standard",
        )
        monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: bundle)
        monkeypatch.setattr(baseline_write_tools, "shared_artifact_lookup", _Model)
        yield opened, log


def _call(tool: str, **arguments: object) -> dict[str, Any]:
    return dict(asyncio.run(mcp_assurance_write.call_tool(tool, arguments)).structured_content)


def _bound(store: Any, name: str = "Bridge") -> str:
    node = str(store.create_node("control-structure-node", name, tlp="TLP:GREEN"))
    store.register_arch_ref(node, _REPLACED, "binds-to")
    return node


def _held(store: Any) -> set[tuple[str, str]]:
    return {(str(ref["assurance_node_id"]), str(ref["arch_artifact_id"])) for ref in store.list_arch_refs()}


def _operations(log: Any) -> list[str]:
    return [str(entry["operation"]) for entry in log.list_entries(limit=100)]


def test_removing_a_reference_answers_what_was_removed_and_records_it(staged: tuple[Any, Any]) -> None:
    store, log = staged
    node = _bound(store)

    answer = _call(
        "assurance_remove_arch_ref", assurance_node_id=node, arch_artifact_id=_REPLACED, ref_type="binds-to",
    )

    assert answer == {
        "assurance_node_id": node, "arch_artifact_id": _REPLACED, "ref_type": "binds-to", "status": "removed",
    }
    assert _held(store) == set()
    assert _operations(log) == ["REMOVE_ARCH_REF"]


def test_removing_a_reference_the_node_does_not_hold_is_not_found(staged: tuple[Any, Any]) -> None:
    store, log = staged
    node = _bound(store)

    answer = _call(
        "assurance_remove_arch_ref", assurance_node_id=node, arch_artifact_id=_ABSENT, ref_type="binds-to",
    )

    assert answer["error"]["code"] == "not_found"
    assert _held(store) == {(node, _REPLACED)}
    assert _operations(log) == []


def test_retargeting_previews_unless_asked_to_move(staged: tuple[Any, Any]) -> None:
    store, log = staged
    node = _bound(store)

    preview = _call("assurance_retarget_arch_refs", from_arch_artifact_id=_REPLACED, to_arch_artifact_id=_SURVIVOR)

    assert preview["dry_run"] is True
    assert preview["moved"] == [{"assurance_node_id": node, "ref_type": "binds-to", "outcome": "moved"}]
    assert _held(store) == {(node, _REPLACED)}
    assert _operations(log) == []

    moved = _call(
        "assurance_retarget_arch_refs", from_arch_artifact_id=_REPLACED, to_arch_artifact_id=_SURVIVOR,
        dry_run=False,
    )

    assert (moved["dry_run"], moved["moved_count"], moved["visibility_limited"]) == (False, 1, False)
    assert _held(store) == {(node, _SURVIVOR)}
    assert sorted(_operations(log)) == ["ADD_ARCH_REF", "REMOVE_ARCH_REF"]


def test_retargeting_to_an_element_the_model_does_not_hold_is_refused_on_that_argument(
    staged: tuple[Any, Any],
) -> None:
    store, _log = staged
    node = _bound(store)

    answer = _call(
        "assurance_retarget_arch_refs", from_arch_artifact_id=_REPLACED, to_arch_artifact_id=_ABSENT,
        dry_run=False,
    )

    assert "error" in answer, answer
    assert "to_arch_artifact_id" in repr(answer["error"])
    assert _held(store) == {(node, _REPLACED)}


def test_the_served_schema_previews_by_default() -> None:
    tools = {tool.name: tool for tool in asyncio.run(mcp_assurance_write.list_tools())}

    retarget = tools["assurance_retarget_arch_refs"].input_schema
    assert retarget["properties"]["dry_run"]["default"] is True
    assert set(retarget["required"]) == {"from_arch_artifact_id", "to_arch_artifact_id"}
    assert set(tools["assurance_remove_arch_ref"].input_schema["required"]) == {
        "assurance_node_id", "arch_artifact_id", "ref_type",
    }
