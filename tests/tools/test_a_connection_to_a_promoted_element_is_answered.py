"""Connecting to an element of the enterprise repository answers what it wrote, and the change list names the
element, not its proxy.

Old behaviour: `POST /api/connections` to an enterprise entity routed the connection through the engagement's
global-artifact reference, wrote it, and then added `gar_artifact_id` and `original_target` to an answer whose
contract declared neither — so the response failed validation and the caller got a 500 for a write that had
happened. `GET /api/sync/changes` listed a promoted element as its proxy, `GAR@…`, an id no architecture read
answers to, beside a row saying the element had been deleted.

Now the create contract declares the reference and the entity asked for, for each end routed that way, as the MCP
tool answers them; and the change list names a reference as the artifact it stands for, in one row.

Every repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from httpx import Response
from starlette.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import as_elements, shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from src.infrastructure.rest.routers.sync.changes import list_changes
from tests.support.api_app import build_api_app

COMPONENT = "APP@1000000701.CnnSrc.ordering"
FUNCTION = "FNC@1000000702.CnnFnc.take-order"
ORIGINAL = "REQ@1000000703.CnnTgt.take-orders-online"
PROXY = "GAR@1000000704.CnnPrx.take-orders-online"
_ROUTED = ("gar_source_id", "original_source", "gar_artifact_id", "original_target")


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _entity_md(artifact_id: str, artifact_type: str, name: str) -> str:
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: {artifact_type}\nname: \"{name}\"\nversion: 0.1.0\n"
        f"status: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## {name}\n"
    )


def _proxy_md() -> str:
    return (
        f"---\nartifact-id: {PROXY}\nartifact-type: global-artifact-reference\nname: Take orders online\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\nglobal-artifact-id: {ORIGINAL}\n"
        "global-artifact-type: entity\nglobal-artifact-entity-type: requirement\n---\n\n"
        f"<!-- §content -->\n\n## Take orders online\n\nEngagement-repo proxy for promoted entity `{ORIGINAL}`.\n"
    )


def _outgoing_md(source_id: str, conn_type: str, target_id: str) -> str:
    return (
        f"---\nsource-entity: {source_id}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n"
        f"<!-- §connections -->\n\n### {conn_type} → {target_id}\n"
    )


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args],
        cwd=root, check=True, capture_output=True,
    )


@pytest.fixture()
def roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """An engagement whose requirement was committed and then promoted: its file is gone, the reference that
    stands for it and the reference's relation are uncommitted, and the enterprise repository holds it."""
    engagement = tmp_path / "engagements" / "ENG-CNN" / "architecture-repository"
    requirement = engagement / "model/motivation/requirement" / f"{ORIGINAL}.md"
    _write(engagement / "model/application/application-component" / f"{COMPONENT}.md",
           _entity_md(COMPONENT, "application-component", "Ordering"))
    _write(engagement / "model/common/function" / f"{FUNCTION}.md", _entity_md(FUNCTION, "function", "Take Order"))
    _write(requirement, _entity_md(ORIGINAL, "requirement", "Take orders online"))
    (engagement / "diagram-catalog" / "diagrams").mkdir(parents=True)
    _git(engagement, "init", "-q")
    _git(engagement, "add", ".")
    _git(engagement, "commit", "-qm", "base")

    requirement.unlink()
    references = engagement / "model/common/global-artifact-reference"
    _write(references / f"{PROXY}.md", _proxy_md())
    _write(references / f"{PROXY}.outgoing.md", _outgoing_md(PROXY, "archimate-association", FUNCTION))
    enterprise = tmp_path / "enterprise-repository"
    _write(enterprise / "model/motivation/requirement" / f"{ORIGINAL}.md",
           _entity_md(ORIGINAL, "requirement", "Take orders online"))
    monkeypatch.setattr(
        "src.infrastructure.mcp.artifact_mcp.context.resolve_workspace_repo_roots",
        lambda _start=None: (engagement.resolve(), enterprise.resolve()),
    )
    return engagement, enterprise


@pytest.fixture()
def rest(roots: tuple[Path, Path]) -> Iterator[TestClient]:
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.dependencies import runtime_catalogs_dependency

    index = shared_artifact_index(list(roots))
    index.refresh()
    gui_state.init_state(ArtifactRepository(as_elements(index), scope=UNRESTRICTED), roots[0], roots[1])
    app = build_api_app(connections_router)
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: build_runtime_catalogs(get_module_registry())
    yield TestClient(app)
    _served.serve_none()


def _connect(
    rest: TestClient, source: str, target: str, *, by: str = "archimate-realization", dry_run: bool = False,
) -> Response:
    return rest.post("/api/connections", json={
        "source_entity": source, "connection_type": by, "target_entity": target, "dry_run": dry_run,
    })


def _routed(answer: dict[str, object]) -> dict[str, object]:
    return {key: answer[key] for key in _ROUTED if key in answer}


class TestConnectingToAnEnterpriseElement:
    def test_rest_answers_the_write_and_names_the_reference_it_went_through(self, rest: TestClient) -> None:
        made = _connect(rest, FUNCTION, ORIGINAL)

        assert made.status_code == 201, made.text
        answer = made.json()
        assert answer["wrote"] is True
        assert _routed(answer) == {"gar_artifact_id": PROXY, "original_target": ORIGINAL}

    def test_a_dry_run_is_answered_too(self, rest: TestClient) -> None:
        planned = _connect(rest, FUNCTION, ORIGINAL, dry_run=True)

        assert planned.status_code == 200, planned.text
        assert _routed(planned.json()) == {"gar_artifact_id": PROXY, "original_target": ORIGINAL}

    def test_mcp_and_rest_name_the_same_reference(self, rest: TestClient) -> None:
        over_mcp = mcp_artifact_server.artifact_add_connection(
            source_entity=FUNCTION, connection_type="archimate-realization", target_entity=ORIGINAL, dry_run=True,
        )
        over_rest = _connect(rest, FUNCTION, ORIGINAL, dry_run=True).json()

        assert _routed(dict(over_mcp)) == _routed(over_rest) != {}

    def test_between_engagement_elements_the_answer_names_no_reference(self, rest: TestClient) -> None:
        made = _connect(rest, COMPONENT, FUNCTION, by="archimate-assignment", dry_run=True)

        assert made.status_code == 200, made.text
        assert _routed(made.json()) == {}


class TestTheChangeListNamesTheElement:
    def test_a_promoted_element_is_one_row_under_its_own_id(self, roots: tuple[Path, Path]) -> None:
        rows = {row["artifact_id"]: row for row in list_changes(roots[0])}

        assert not [listed for listed in rows if listed.startswith("GAR@")]
        element = rows[ORIGINAL]
        assert (element["record_type"], element["artifact_type"]) == ("entity", "requirement")
        assert element["name"] == "Take orders online"
        assert element["file_status"] == "modified", "it is still there: a reference replaced its file"

    def test_the_relations_held_at_its_reference_are_listed_with_it(self, roots: tuple[Path, Path]) -> None:
        rows = {row["artifact_id"]: row for row in list_changes(roots[0])}

        assert "connections" in rows[ORIGINAL]["changes"]
