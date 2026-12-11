"""A write of one table's rows answers the findings it caused or touched, and counts the rest.

Before, every row write answered every warning of the whole document: thirty rows of one table with a
value its column does not take made each later write of any other table answer thirty warnings. Held
here on a stress analysis this test writes, on both surfaces:

* a write of another table answers none of the thirty and counts them;
* a write of the table they are in answers them, since they are about what the author is writing;
* a warning the write causes in another table is answered, though it is not about the table written;
* a write that is refused answers every finding, as before;
* nothing is lost: `artifact_verify` on the document lists every finding.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.artifact_mcp.write.document import artifact_edit_document_table
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import documents, state
from tests.support.api_app import build_api_app
from tests.support.mcp_client_session import answer_as_a_client
from tests.support.rest_state import reset_state_for_test
from tests.support.typed_table_documents import (
    STRESS_ANALYSIS,
    document_path,
    document_text,
    document_type,
    repository_in,
    table_of,
    table_text,
)

_WRONG = 30


@pytest.fixture()
def doc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A stress analysis whose thirty stressors each state a `set` the column does not take."""
    root = repository_in(tmp_path, STRESS_ANALYSIS)
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    (enterprise / "model").mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    schema = document_type(STRESS_ANALYSIS)
    path = document_path(root, schema)
    rows = {
        "stressors": [{"stressor": f"Stressor {number} happens", "set": "desing"} for number in range(_WRONG)],
        "end-states": [{"end_state": "Orders cannot be paid"}],
        "adaptations": [{"end_states": "E1", "candidate_architecture": "naive", "reasoning": "Nothing changes."}],
    }
    tables = {name: table_text(table_of(schema, name), held) for name, held in rows.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        document_text(schema, tables).replace("artifact-id: DOC@1000000003.Doc.doc", f"artifact-id: {path.stem}"),
        encoding="utf-8",
    )
    state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        yield path
    finally:
        reset_state_for_test()


def _root(doc: Path) -> Path:
    return next(parent for parent in doc.parents if parent.name == "architecture-repository")


def _over_mcp(doc: Path, table: str, *rows: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    answered = artifact_edit_document_table(
        artifact_id=doc.stem, table=table, rows=list(rows),  # type: ignore[arg-type]  # as a client sends them
        dry_run=dry_run, repo_root=str(_root(doc)),
    )
    return dict(answered["verification"])  # type: ignore[call-overload]


def _over_rest(doc: Path, table: str, *rows: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    with TestClient(build_api_app(documents.router)) as client:
        answered = client.patch(f"/api/documents/{doc.stem}/tables/{table}", json={"rows": rows, "dry_run": dry_run})
    assert answered.status_code == 200, answered.text[:600]
    return dict(answered.json()["verification"])


SURFACES = {"MCP": _over_mcp, "REST": _over_rest}


def _every_finding(doc: Path) -> list[dict[str, Any]]:
    verified = answer_as_a_client(mcp_read, "artifact_verify", path=str(doc), repo_root=str(_root(doc)), limit=200)
    assert "error" not in verified and not verified.get("next_cursor"), str(verified)[:400]
    assert len(verified["issues"]) == sum(verified["counts"].values()), "the verify lists every finding it counts"
    return list(verified["issues"])


def _about_the_set(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [issue for issue in issues if "desing" in issue["message"]]


def test_the_fixture_holds_a_warning_for_every_wrong_row(doc: Path) -> None:
    assert len(_about_the_set(_every_finding(doc))) == _WRONG


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_a_write_of_another_table_answers_none_of_them_and_counts_them(doc: Path, surface: str) -> None:
    verification = SURFACES[surface](doc, "end-states", {"op": "add", "values": {"end_state": "Stock is oversold"}})

    assert _about_the_set(verification["issues"]) == []
    assert verification["other_warnings"] >= _WRONG
    assert len(verification["issues"]) + verification["other_warnings"] == len(_every_finding(doc))


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_a_write_of_the_table_they_are_in_answers_them(doc: Path, surface: str) -> None:
    verification = SURFACES[surface](
        doc, "stressors", {"op": "add", "values": {"stressor": "One more happens", "set": "design"}},
    )

    assert len(_about_the_set(verification["issues"])) == _WRONG


@pytest.mark.parametrize("surface", sorted(SURFACES))
def test_a_warning_the_write_causes_in_another_table_is_answered(doc: Path, surface: str) -> None:
    verification = SURFACES[surface](doc, "end-states", {"op": "remove", "row_id": "E1", "based_on": {
        "end_state": "Orders cannot be paid",
    }})

    caused = [issue for issue in verification["issues"] if issue["code"] == "W168"]
    assert len(caused) == 1 and "E1" in caused[0]["message"] and "adaptations" in caused[0]["message"]
    assert _about_the_set(verification["issues"]) == []


def test_a_refused_write_answers_every_finding(doc: Path) -> None:
    stored = doc.read_text(encoding="utf-8")
    doc.write_text(stored.replace("| S1 |", "| X1 |", 1), encoding="utf-8")

    verification = _over_mcp(doc, "end-states", {"op": "add", "values": {"end_state": "Stock is oversold"}})

    assert [issue["code"] for issue in verification["issues"] if issue["severity"] == "error"] == ["E163"]
    assert verification["valid"] is False and "other_warnings" not in verification
    assert len(_about_the_set(verification["issues"])) == _WRONG
    assert "| X1 |" in doc.read_text(encoding="utf-8") and "Stock is oversold" not in doc.read_text(encoding="utf-8")
