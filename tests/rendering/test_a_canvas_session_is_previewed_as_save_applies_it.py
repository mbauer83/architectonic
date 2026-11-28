"""A canvas session's picture is the stored diagram with its part commands applied exactly as Save applies them.

`POST /api/diagrams/{id}/parts/preview` answers the content, the drawn SVG and the type's findings after the
session's commands — or the first command the rules refuse — and writes nothing. The canvas of a type whose order is
its layout reads every place it offers from this answer, so the picture it shows is the one Save would write.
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
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

DIAGRAM = "SEQ@1790000000.SeqPrv.ordering"


def _repo(root: Path) -> Path:
    repo = root / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    created = mcp.artifact_create_diagram(
        diagram_type="sequence", name="Ordering", artifact_id=DIAGRAM, diagram_entities={
            "lifeline": [{"id": "a", "label": "Shop"}, {"id": "b", "label": "Bank"}],
            "message": [{"id": "m1", "label": "pay"}]},
        diagram_connections=[
            {"id": "m1f", "conn_type": "seq-from", "source": "m1", "target": "a"},
            {"id": "m1t", "conn_type": "seq-to", "source": "m1", "target": "b"},
        ], dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    return repo


@pytest.fixture
def client(tmp_path: Path) -> Iterator[tuple[Path, TestClient]]:
    repo = _repo(tmp_path)
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield repo, test_client
    finally:
        reset_state_for_test()


def _preview(test_client: TestClient, commands: list[dict[str, Any]]) -> dict[str, Any]:
    answer = test_client.post(f"/api/diagrams/{DIAGRAM}/parts/preview", json={"commands": commands})
    assert answer.status_code == 200, answer.text
    return answer.json()


_REPLY = [{"op": "diagram.part.create", "node": "m2", "kind": "message", "fields": {"label": "paid", "arrow": "reply"},
           "ends": [{"connection": "seq-from", "node": "b", "link": "m2f"},
                    {"connection": "seq-to", "node": "a", "link": "m2t"}], "at": {"after": "m1"}}]


def test_the_session_content_and_its_picture_are_answered_and_nothing_is_written(
    client: tuple[Path, TestClient],
) -> None:
    repo, test_client = client
    before = next((repo / "diagram-catalog" / "diagrams").rglob("SEQ@*.puml")).read_text(encoding="utf-8")

    answer = _preview(test_client, _REPLY)

    assert [one["id"] for one in answer["diagram_entities"]["message"]] == ["m1", "m2"]
    assert answer["refusal"] is None
    assert answer["svg"] and "paid" in answer["svg"]
    assert next((repo / "diagram-catalog" / "diagrams").rglob("SEQ@*.puml")).read_text(encoding="utf-8") == before


def test_a_reply_answering_no_call_is_advised_and_not_stored_before(client: tuple[Path, TestClient]) -> None:
    _, test_client = client
    lone_reply = [{**_REPLY[0], "ends": [{"connection": "seq-from", "node": "a", "link": "m2f"},
                                         {"connection": "seq-to", "node": "b", "link": "m2t"}]}]

    advice = [one for one in _preview(test_client, lone_reply)["findings"] if one["code"] == "A450"]

    assert advice and advice[0]["severity"] == "advice" and advice[0]["stored"] is False
    assert "m2" in advice[0]["subjects"]


def test_a_refused_command_is_answered_with_its_position_and_code(client: tuple[Path, TestClient]) -> None:
    _, test_client = client
    unknown_end = [{**_REPLY[0], "ends": [{"connection": "seq-from", "node": "nobody", "link": "m2f"},
                                          {"connection": "seq-to", "node": "a", "link": "m2t"}]}]

    answer = _preview(test_client, unknown_end)

    assert answer["diagram_entities"] is None and answer["svg"] is None
    assert answer["refusal"]["command"] == 0 and answer["refusal"]["op"] == "diagram.part.create"
    assert answer["refusal"]["code"].startswith("E")
