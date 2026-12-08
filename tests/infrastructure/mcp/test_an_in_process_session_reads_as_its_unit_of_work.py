"""A tool call made in-process reads repository content as the unit of work around it does.

With no HTTP request, the MCP middleware binds the reader's and the writer's scope to "whatever this unit
of work has". It bound them as `reader_scope` and `writer_scope` themselves, and each, asked for the scope,
read the variable the binding had just replaced with itself: the recursion ran until the stack did, and
every in-process read of repository content — `artifact_query_read_artifact` of any id, present or not —
answered "Error executing tool". Met calling every read tool through a client session on a copy of the
self-model.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.visibility import UNRESTRICTED, bound_scopes, reader_scope, reading_with
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from tests.support.mcp_client_session import answer_as_a_client


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    enterprise = tmp_path / "enterprise"
    (enterprise / "model").mkdir(parents=True)
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    return root


def test_an_in_process_read_answers_the_artifact(repo: Path) -> None:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name="Order System", dry_run=False, repo_root=str(repo),
    )

    answer = answer_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id=str(made["artifact_id"]))

    assert "error" not in answer, answer
    assert "Order System" in str(answer)


def test_an_in_process_read_of_an_unknown_id_says_so(repo: Path) -> None:
    answer = answer_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id="APP@1.none")

    assert "not found" in str(answer), answer


def test_the_bound_scopes_are_what_was_bound_outside() -> None:
    reads, _writes = bound_scopes()
    assert reads() == UNRESTRICTED
    with reading_with(reads):
        assert reader_scope() == UNRESTRICTED
