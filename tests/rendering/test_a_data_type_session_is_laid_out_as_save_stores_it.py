"""A data-type canvas session moves cards, and its picture is the one Save stores (DT-28, CC-L3).

`POST …/parts/preview` draws a data-type diagram from the layout Save would store: none while nothing was moved —
PlantUML's picture, byte for byte — the stored one with the session's moves applied, the picture taken over whole by
the first move, and none again after *Automatic layout*. Save (`PUT /api/diagrams/{id}`) stores that layout beside
the session's commands, and a card the session adds to a laid-out diagram is placed beside its neighbours.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.diagram_types.datatype._relations import safe_alias
from src.domain.artifact_id import canonical_entity_key
from src.domain.diagrams.layout.geometry import Extent
from src.domain.diagrams.layout.rendered_picture import RenderedPicture
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

DIAGRAM = "DATATY@1790000000.DtLay1.persistence"

_ENTITIES = {"classifier": [
    {"id": "art", "label": "Artifact", "classifier_kind": "class",
     "attributes": [{"id": "a1", "name": "name", "type": {"kind": "primitive", "name": "String"}}]},
    {"id": "doc", "label": "Document", "classifier_kind": "class"},
    {"id": "tag", "label": "Tag", "classifier_kind": "class"},
]}
_LINES = [
    {"id": "g1", "conn_type": "dt-generalization", "source": "doc", "target": "art"},
    {"id": "t1", "conn_type": "dt-association", "source": "doc", "target": "tag", "src_multiplicity": "1",
     "tgt_multiplicity": "*", "tgt_role": "tags"},
]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[tuple[Path, TestClient]]:
    repo = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    created = mcp.artifact_create_diagram(
        diagram_type="datatype", name="Persistence", artifact_id=DIAGRAM, diagram_entities=_ENTITIES,
        diagram_connections=_LINES, dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield repo, test_client
    finally:
        reset_state_for_test()


def _preview(test_client: TestClient, commands: list[dict[str, Any]] | None = None,
             layout: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"commands": commands or []}
    if layout is not None:
        body["layout"] = layout
    answer = test_client.post(f"/api/diagrams/{DIAGRAM}/parts/preview", json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _picture(svg: str) -> RenderedPicture:
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture
    return picture


def _stays(drawn: Extent | None, laid_out: Extent | None) -> bool:
    """Whether a card PlantUML drew is where the layout that took its picture over draws it.

    A layout states whole numbers and PlantUML's picture does not: where GraphViz put a card at 77.29 the
    layout holds 77, so a card that stays is one no edge of which moved by more than that rounding. On a
    GraphViz that happens to place cards on whole numbers the two are equal, which is all an equality
    here ever showed.
    """
    if drawn is None or laid_out is None:
        return False
    return all(
        abs(getattr(drawn, edge) - getattr(laid_out, edge)) <= 0.5 for edge in ("left", "top", "right", "bottom")
    )


def _moved(record: str, x: int, y: int) -> dict[str, Any]:
    return {"patch": {"elements": {record: {"value": {"x": x, "y": y}}}}}


def _stored(repo: Path) -> dict[str, Any]:
    return dict(parse_diagram_file(next((repo / "diagram-catalog" / "diagrams").rglob("DATATY@*.puml"))).frontmatter)


def _ids(repo: Path) -> dict[str, str]:
    """Each card's id as the create stored it, by its label."""
    return {card["label"]: card["id"] for card in _stored(repo)["diagram-entities"]["classifier"]}


def _key(record_id: str) -> str:
    """A record's layout key: its id in the canonical spelling the layout block holds."""
    return canonical_entity_key(record_id)


def test_nothing_moved_is_plantuml_s_picture_and_no_layout(client: tuple[Path, TestClient]) -> None:
    repo, test_client = client

    answer = _preview(test_client)

    assert answer["laid_out"] is False
    assert _picture(answer["svg"]).extent_of(safe_alias(_ids(repo)["Tag"])) is not None


def test_the_first_move_takes_the_picture_over_and_places_the_card(client: tuple[Path, TestClient]) -> None:
    repo, test_client = client
    ids = _ids(repo)
    before = _picture(_preview(test_client)["svg"])

    answer = _preview(test_client, layout=_moved(ids["Tag"], 600, 400))

    assert answer["laid_out"] is True
    after = _picture(answer["svg"])
    tag = after.extent_of(safe_alias(ids["Tag"]))
    assert tag is not None and (round(tag.left), round(tag.top)) == (600, 400)
    for label in ("Artifact", "Document"):
        assert _stays(before.extent_of(safe_alias(ids[label])), after.extent_of(safe_alias(ids[label]))), label


def test_automatic_layout_sets_the_layout_aside(client: tuple[Path, TestClient]) -> None:
    _, test_client = client

    answer = _preview(test_client, layout={"automatic": True})

    assert answer["laid_out"] is False


def test_save_stores_the_session_s_layout_and_the_stored_picture_is_drawn_from_it(
    client: tuple[Path, TestClient],
) -> None:
    repo, test_client = client
    tag_id = _ids(repo)["Tag"]
    stored = _stored(repo)
    # As the canvas saves: the membership it read, the diagram's own content with it, and the session's moves.
    saved = test_client.put(f"/api/diagrams/{DIAGRAM}", json={
        "name": "Persistence", "diagram_type": "datatype", "entity_ids": [], "connection_ids": [], "commands": [],
        "diagram_entities": {**stored["diagram-entities"], "_connections": stored["connections"]},
        "layout_patch": _moved(tag_id, 600, 400)["patch"], "dry_run": False,
    })
    assert saved.status_code == 200, saved.text
    issues = saved.json()["verification"]["issues"]
    assert saved.json()["wrote"] is True, [one["message"] for one in issues if one["severity"] == "error"]

    layout = _stored(repo)["layout"]
    assert layout["elements"][_key(tag_id)] == {"x": 600, "y": 400}
    assert set(layout["elements"]) == {_key(one) for one in _ids(repo).values()}, "the picture is taken over whole"
    shown = test_client.get(f"/api/diagrams/{DIAGRAM}/svg")
    assert shown.status_code == 200, shown.text
    tag = _picture(shown.text).extent_of(safe_alias(tag_id))
    assert tag is not None and (round(tag.left), round(tag.top)) == (600, 400)


def test_a_card_added_to_a_laid_out_diagram_is_placed_and_the_others_stay(client: tuple[Path, TestClient]) -> None:
    repo, test_client = client
    ids = _ids(repo)
    moved = _picture(_preview(test_client, layout=_moved(ids["Tag"], 600, 400))["svg"])

    added = _picture(_preview(
        test_client, commands=[{"op": "diagram.part.create", "node": "ref", "kind": "classifier",
                                "fields": {"label": "Reference", "classifier_kind": "class"}}],
        layout=_moved(ids["Tag"], 600, 400))["svg"])

    placed = added.extent_of(safe_alias("ref"))
    assert placed is not None
    for label, record in ids.items():
        assert added.extent_of(safe_alias(record)) == moved.extent_of(safe_alias(record)), label
        drawn = added.extent_of(safe_alias(record))
        assert drawn is not None and not drawn.encloses(placed), f"Reference is drawn over {label}"


def test_a_layout_that_leaves_a_line_no_route_is_said_and_keeps_every_place(
    client: tuple[Path, TestClient],
) -> None:
    repo, test_client = client
    ids = _ids(repo)
    artifact = _picture(_preview(test_client)["svg"]).extent_of(safe_alias(ids["Artifact"]))
    assert artifact is not None

    answer = _preview(test_client, layout=_moved(ids["Tag"], round(artifact.left) + 5, round(artifact.top) + 5))

    assert answer["laid_out"] is True
    said = [warning for warning in answer["warnings"] if "no route that keeps every rule" in warning]
    assert said and "drawn as one straight line" in said[0]
    tag = _picture(answer["svg"]).extent_of(safe_alias(ids["Tag"]))
    assert tag is not None and (round(tag.left), round(tag.top)) == (round(artifact.left) + 5, round(artifact.top) + 5)


def test_check_layout_names_a_card_moved_over_another(client: tuple[Path, TestClient]) -> None:
    repo, test_client = client
    ids = _ids(repo)
    artifact = _picture(_preview(test_client)["svg"]).extent_of(safe_alias(ids["Artifact"]))
    assert artifact is not None

    # Over Artifact's right edge, not inside it: every line still has a route.
    answer = _preview(test_client, layout=_moved(ids["Tag"], round(artifact.right) - 10, round(artifact.top)))

    assert answer["laid_out"] is True, answer["warnings"]
    overlaps = [one for one in answer["layout_breaches"] if one["defect"] == "two shapes drawn over each other"]
    assert overlaps and {ids["Tag"], ids["Artifact"]} <= set(overlaps[0]["nodes"])


def test_each_line_is_answered_from_its_source_with_its_end_texts_and_its_stated_route(
    client: tuple[Path, TestClient],
) -> None:
    repo, test_client = client
    ids = _ids(repo)
    route = {"label": {"at": 0.5, "dx": 0, "dy": 0}}

    answer = _preview(test_client, layout={"patch": {"elements": {ids["Tag"]: {"value": {"x": 600, "y": 400}}},
                                                     "relations": {"t1": {"value": route}}}})

    doc = _picture(answer["svg"]).extent_of(safe_alias(ids["Document"]))
    assert doc is not None
    lines = {line["key"]: line for line in answer["drawn_lines"]}
    assert {"g1", "t1"} <= set(lines)
    tags = lines["t1"]
    start = tags["course"][0]
    assert doc.left - 1 <= start["x"] <= doc.right + 1 and doc.top - 1 <= start["y"] <= doc.bottom + 1
    assert tags["ends"][0] is not None and tags["ends"][1] is not None, "1 at Document, tags * at Tag"
    assert {key: value for key, value in tags["route"].items() if value is not None} == route
    assert lines["g1"]["decorated"] == [False, True], "a generalization's head is at its target"
