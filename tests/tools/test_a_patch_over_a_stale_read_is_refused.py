"""A patch stated against a diagram that changed since it was read is refused, as a replacement over one is.

A patch names ids its caller read: the message to relabel, the element to take off. Two writers patching one
diagram each wrote over whatever it held by then, so the second removed or relabelled a part of a diagram it
had never seen. `PATCH /api/diagrams/{id}` and `artifact_patch_diagram` now take the `base_revision` a
replacement takes, checked by the same refusal (`diagram_revision.refuse_a_stale_write`): 409 over REST, an
error over MCP, on a dry run too. Without it a patch applies to whatever the diagram holds, as a replacement
without it does.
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
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.mcp_client_session import answer_as_a_client
from tests.support.patched_diagrams import repository, sequence, stored_text
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


@pytest.fixture
def diagram(repo: Path) -> str:
    return sequence(repo, messages=3)


@pytest.fixture
def client(repo: Path, diagram: str) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _relabelling(message: str, label: str, revision: object, *, dry_run: bool = False) -> dict[str, Any]:
    return {
        "parts": [{"op": "diagram.part.edit", "node": message, "fields": {"label": label}}],
        "base_revision": revision, "dry_run": dry_run,
    }


def test_the_second_of_two_writers_is_refused(repo: Path, diagram: str, client: TestClient) -> None:
    first = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    second = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    assert first == second

    written = client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m0", "first writer", first))
    assert written.status_code == 200, written.text
    assert written.json()["wrote"] is True
    after_first = stored_text(repo, diagram)

    refused = client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m1", "second writer", second))

    assert refused.status_code == 409, refused.text
    message = refused.json()["detail"]["message"]
    assert "changed since it was read" in message
    assert "what it draws" in message
    assert "Read it again" in message
    assert stored_text(repo, diagram) == after_first


def test_a_dry_run_answers_the_refusal_the_write_would(repo: Path, diagram: str, client: TestClient) -> None:
    read = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    assert client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m0", "first", read)).status_code == 200

    tried = client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m1", "second", read, dry_run=True))

    assert tried.status_code == 409, tried.text


def test_the_revision_a_write_leaves_is_the_next_one_to_state(repo: Path, diagram: str, client: TestClient) -> None:
    read = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    assert client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m0", "first", read)).status_code == 200
    again = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    assert again != read

    written = client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m1", "second", again))

    assert written.status_code == 200, written.text
    assert "second" in stored_text(repo, diagram)


def test_a_patch_stating_no_revision_applies_to_what_the_diagram_holds(
    repo: Path, diagram: str, client: TestClient,
) -> None:
    read = client.get(f"/api/diagrams/{diagram}").json()["revision"]
    assert client.patch(f"/api/diagrams/{diagram}", json=_relabelling("m0", "first", read)).status_code == 200
    unguarded = {key: value for key, value in _relabelling("m1", "second", None).items() if key != "base_revision"}

    written = client.patch(f"/api/diagrams/{diagram}", json=unguarded)

    assert written.status_code == 200, written.text
    text = stored_text(repo, diagram)
    assert "first" in text
    assert "second" in text


def test_a_revision_alone_states_nothing_to_change(diagram: str, client: TestClient) -> None:
    read = client.get(f"/api/diagrams/{diagram}").json()["revision"]

    refused = client.patch(f"/api/diagrams/{diagram}", json={"base_revision": read, "dry_run": False})

    assert refused.status_code == 400, refused.text


def _read_over_mcp(diagram: str, **asked: str) -> dict[str, Any]:
    answered = answer_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id=diagram, **asked)
    assert "error" not in answered, answered
    return dict(answered["result"])


def test_an_mcp_patch_over_a_stale_revision_is_refused(
    repo: Path, diagram: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The revision is the one MCP's own read answers, for a type the layout query cannot draw too."""
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(repo))
    (tmp_path / "enterprise" / "model").mkdir(parents=True)
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(tmp_path / "enterprise"))
    read = _read_over_mcp(diagram, detail="full")["revision"]
    assert isinstance(read, str)
    assert _read_over_mcp(diagram, section="puml")["revision"] == read

    def relabel(message: str, label: str, *, dry_run: bool) -> dict[str, object]:
        return artifact_patch_diagram(
            artifact_id=diagram, parts=[{"op": "diagram.part.edit", "node": message, "fields": {"label": label}}],
            base_revision=read, dry_run=dry_run, repo_root=str(repo),
        )

    assert relabel("m0", "first writer", dry_run=False)["wrote"] is True
    after_first = stored_text(repo, diagram)

    for dry_run in (True, False):
        with pytest.raises(ValueError, match="changed since it was read"):
            relabel("m1", "second writer", dry_run=dry_run)
    assert stored_text(repo, diagram) == after_first
