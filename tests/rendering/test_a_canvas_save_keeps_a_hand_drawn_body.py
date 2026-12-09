"""A canvas save never discards what a diagram's body draws by hand (ADR@1783406738: the diagram owns its body).

Adding one element on the canvas of a diagram whose body drew its own team boxes replaced the body with the
one its composition generates, and the boxes were gone from the file. A replacement — `PUT /api/diagrams/{id}`
and MCP `artifact_replace_diagram`, the same save — now refuses a body written by hand, naming what it would
lose, unless it gives the body up (`manual_layout: false`). The diagram read says so first, so the editor does
not offer a canvas whose save would be refused. Arranging alone writes the layout block and keeps the body.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp.types import TextContent

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import stable_id
from src.domain.repository.frontmatter import parse_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.diagram_composition import DiagramReplacement
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_replace_diagram
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.hand_drawn_scenes import TEAM_BOX, drawn_by_hand
from tests.support.mcp_client_session import call_as_a_client
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

#: A PlantUML alias as the renderer spells one, a further drawing's or a first: what a reader is never shown.
RAW_ALIAS = re.compile(r"[A-Z]{2,4}_\w+__\d|\b[A-Z]{2,4}_[A-Za-z0-9_-]{6,}\b")


@pytest.fixture
def model(rendered_model: RenderedModel) -> RenderedModel:
    """A copy of the model built once per worker: each test here writes to its own."""
    return rendered_model


@pytest.fixture
def client(model: RenderedModel) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED), model.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _new_element(model: RenderedModel) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="business-actor", name="Auditor", summary="Reads the books.", dry_run=False,
        repo_root=str(model.repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _with_one_more(detail: dict[str, object], added: str, **stated: object) -> dict[str, object]:
    """What the canvas sends when one element is added from the search panel and saved."""
    entity_ids = detail["entity_ids_used"]
    assert isinstance(entity_ids, list)
    return {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": [*entity_ids, added], "connection_ids": detail["connection_ids_used"],
        **({"diagram_entities": detail["diagram_entities"]} if detail.get("diagram_entities") else {}),
        "dry_run": False, **stated,
    }


def test_the_read_says_the_body_is_written_by_hand(model: RenderedModel, client: TestClient) -> None:
    generated = client.get(f"/api/diagrams/{Path(model.scenes['groupings'].path).stem}").json()
    assert "written_by_hand" not in generated

    detail = client.get(f"/api/diagrams/{drawn_by_hand(model).stem}").json()

    assert "Team / Project A" in detail["written_by_hand"]
    assert detail["hand_drawn"]["boxes"] == ["Team / Project A"]
    assert not RAW_ALIAS.search(detail["written_by_hand"])


def test_a_rest_canvas_save_is_refused_and_the_body_kept(model: RenderedModel, client: TestClient) -> None:
    path = drawn_by_hand(model)
    before = path.read_bytes()
    added = _new_element(model)
    detail = client.get(f"/api/diagrams/{path.stem}").json()

    saved = client.put(f"/api/diagrams/{path.stem}", json=_with_one_more(detail, added))

    assert saved.status_code == 400, saved.text
    error = saved.json()["detail"]
    assert error["message"].startswith(f"Diagram '{path.stem}' has a picture drawn by hand: ")
    assert "Team / Project A" in error["message"]
    assert not RAW_ALIAS.search(error["message"])
    assert path.read_bytes() == before


def test_the_refusal_carries_a_code_and_what_the_hand_drew_as_the_read_names_it(
    model: RenderedModel, client: TestClient,
) -> None:
    """B200 5.7: an editor words the refusal itself, from the code and the constructs, and names no field. The
    sentence stays as it is for a caller that states the field."""
    path = drawn_by_hand(model)
    detail = client.get(f"/api/diagrams/{path.stem}").json()

    saved = client.put(f"/api/diagrams/{path.stem}", json=_with_one_more(detail, _new_element(model)))

    error = saved.json()["detail"]
    assert error["code"] == "drawn_by_hand"
    assert error["details"]["field"] == "manual_layout" and error["details"]["manual_layout"] is False
    assert error["details"]["hand_drawn"] == detail["hand_drawn"]
    assert "Team / Project A" in error["details"]["hand_drawn"]["boxes"]
    assert error["message"].endswith("state manual_layout: false to give the hand-drawn picture up.")


@pytest.mark.parametrize("surface", ["rest-arrange", "mcp-arrange", "mcp-edit"])
def test_a_write_that_would_redraw_the_picture_reports_its_cause(
    model: RenderedModel, client: TestClient, monkeypatch: pytest.MonkeyPatch, surface: str,
) -> None:
    path = drawn_by_hand(model)
    before = path.read_bytes()
    detail = client.get(f"/api/diagrams/{path.stem}").json()
    intent = {"intent": "create_grouping", "label": "Pair", "keys": [stable_id(model.ids["customer"])]}
    if surface == "rest-arrange":
        response = client.post(f"/api/diagrams/{path.stem}/layout/arrange", json={"intents": [intent]})
        assert response.status_code == 400, response.text
        error = response.json()["detail"]
    else:
        monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(model.repo))
        tool, args = (
            ("artifact_arrange_diagram", {"intents": [intent]}) if surface == "mcp-arrange"
            else ("artifact_edit_diagram", {"entity_ids": detail["entity_ids_used"]})
        )
        result = call_as_a_client(mcp.mcp_write, tool, artifact_id=path.stem, **args)
        assert result.is_error
        error = parse_yaml(next(block.text for block in result.content if isinstance(block, TextContent)))["error"]
        assert error["path"] == "manual_layout"
        assert "artifact_edit_diagram" in error["message"]

    assert error["code"] == "drawn_by_hand"
    assert error["details"] == {
        "field": "manual_layout", "manual_layout": False, "hand_drawn": detail["hand_drawn"],
    }
    assert path.read_bytes() == before


def test_arrange_reports_a_marked_hand_drawn_picture(model: RenderedModel, client: TestClient) -> None:
    path = Path(model.scenes["top-to-bottom"].path)
    marked = mcp.artifact_edit_diagram(
        artifact_id=path.stem, manual_layout=True, dry_run=False, repo_root=str(model.repo),
    )
    assert marked["wrote"], marked
    before = path.read_bytes()
    response = client.post(f"/api/diagrams/{path.stem}/layout/arrange", json={"intents": [{
        "intent": "align", "edge": "left", "keys": [stable_id(model.ids[key]) for key in ("customer", "clerk")],
    }]})

    assert response.status_code == 400, response.text
    error = response.json()["detail"]
    assert error["code"] == "drawn_by_hand"
    assert error["details"] == {
        "field": "manual_layout", "manual_layout": True,
        "hand_drawn": {"boxes": [], "elements": [], "relations": [], "directions": []},
    }
    assert path.read_bytes() == before


def test_an_mcp_canvas_save_is_refused_and_the_body_kept(model: RenderedModel) -> None:
    path = drawn_by_hand(model)
    before = path.read_bytes()
    added = _new_element(model)
    fm = parse_frontmatter(before.decode("utf-8"))
    replacement = DiagramReplacement.model_validate({
        "diagram_type": fm["diagram-type"], "name": fm["name"],
        "entity_ids": [*fm["entity-ids-used"], added], "connection_ids": fm["connection-ids-used"],
        "dry_run": False,
    })

    with pytest.raises(ValueError, match="Team / Project A"):
        artifact_replace_diagram(artifact_id=path.stem, replacement=replacement, repo_root=str(model.repo))

    assert path.read_bytes() == before


def test_giving_the_body_up_writes_the_generated_one(model: RenderedModel, client: TestClient) -> None:
    path = drawn_by_hand(model)
    added = _new_element(model)
    detail = client.get(f"/api/diagrams/{path.stem}").json()

    saved = client.put(f"/api/diagrams/{path.stem}", json=_with_one_more(detail, added, manual_layout=False))

    assert saved.status_code == 200, saved.text
    written = path.read_text(encoding="utf-8")
    assert "Team / Project A" not in written
    assert added in parse_frontmatter(written)["entity-ids-used"]


def test_arranging_alone_keeps_the_hand_drawn_body(model: RenderedModel, client: TestClient) -> None:
    path = drawn_by_hand(model)
    geometry = client.get(f"/api/diagrams/{path.stem}/layout/geometry").json()
    element = geometry["elements"][0]
    extent = element["extent"]

    moved = client.patch(f"/api/diagrams/{path.stem}/layout", json={"patch": {"elements": {
        element["key"]: {"value": {"x": round(extent["left"]) + 40, "y": round(extent["top"]) + 40}, "based_on": None},
    }}, "dry_run": False})

    assert moved.status_code == 200, moved.text
    assert TEAM_BOX in path.read_text(encoding="utf-8")


def test_the_canvas_preview_of_an_addition_is_refused_as_its_save_is(model: RenderedModel, client: TestClient) -> None:
    """The canvas previews an addition before it saves one. Composed over a hand-drawn body, the preview drew a
    generated picture with automatic boxes and without the hand's, and the save that followed was refused: the
    preview promised a write the product does not make. It is now refused with the save's own answer."""
    path = drawn_by_hand(model)
    added = _new_element(model)
    detail = client.get(f"/api/diagrams/{path.stem}").json()
    addition = _with_one_more(detail, added)
    addition.pop("dry_run")

    previewed = client.post(f"/api/diagrams/{path.stem}/layout/geometry/preview", json=addition)
    saved = client.put(f"/api/diagrams/{path.stem}", json=_with_one_more(detail, added))

    assert saved.status_code == 400, saved.text
    assert previewed.status_code == saved.status_code, previewed.text
    answered = {key: value for key, value in previewed.json()["detail"].items() if key != "request_id"}
    assert answered == {key: value for key, value in saved.json()["detail"].items() if key != "request_id"}
    assert "Team / Project A" in previewed.json()["detail"]["message"]


def test_the_canvas_preview_of_a_generated_body_is_still_drawn(model: RenderedModel, client: TestClient) -> None:
    path = Path(model.scenes["groupings"].path)
    added = _new_element(model)
    addition = _with_one_more(client.get(f"/api/diagrams/{path.stem}").json(), added)
    addition.pop("dry_run")

    previewed = client.post(f"/api/diagrams/{path.stem}/layout/geometry/preview", json=addition)

    assert previewed.status_code == 200, previewed.text
    assert any(one.get("key") == stable_id(added) for one in previewed.json()["elements"])
