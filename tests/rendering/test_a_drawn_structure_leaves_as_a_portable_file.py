"""Sequence, activity and data-type diagrams leave as portable files holding what their pictures draw, and of each of
their own items what the diagram page's sidebar shows.

Each type keeps more in its `diagram-entities` than its picture draws, and states beside its renderer what the
picture draws (`PortableContents`). Over the product's own path — the diagram written with the authoring tool,
drawn by PlantUML, the file asked for at its address — the tests hold that each own item carries what the sidebar's
entity read serves of it (its status, domain and body, or the metadata its type declares in place of a body), that
a stored field the sidebar does not show is nowhere in the file, and that one it shows leaves only there: never in
the picture, the attributes, the relations or the data the reader maps the picture by (XC1, XC4, XC9 and XC11,
extended per type). The reader still has what it finds the picture's elements and relations by.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.diagrams.portable_reading import exported_content
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.picture_reading.portable_file import ReaderBundle
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _portable
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_DATA = re.compile(r'<script type="application/json" id="pr-data">(.*?)</script>', re.DOTALL)
_PICTURE = re.compile(r'<div class="pr-picture[^>]*>(.*?)</div><aside', re.DOTALL)

SEQUENCE = "SEQ@1790000000.PrtSq1.ordering"
ACTIVITY = "ACT@1790000000.PrtAc1.fulfilment"
DATATYPE = "DATATY@1790000000.PrtDt1.persistence"

_SEQUENCE_ENTITIES = {
    "lifeline": [
        {"id": "shop", "label": "Shop", "participant_type": "actor", "note": "UNDRAWN lifeline remark"},
        {"id": "stock", "label": "Stock"},
    ],
    "message": [
        {"id": "m1", "label": "reserve", "activate_target": True},
        {"id": "m2", "label": "reserved", "arrow": "reply"},
        {"id": "m3", "label": "finished", "arrow": "return"},
    ],
    "note": [{"id": "n1", "text": "Drawnremark", "lifeline_ids": ["stock"], "after_message_id": "m1"}],
}
_SEQUENCE_LINKS = [
    {"id": "c1", "conn_type": "seq-from", "source": "m1", "target": "shop"},
    {"id": "c2", "conn_type": "seq-to", "source": "m1", "target": "stock"},
    {"id": "c3", "conn_type": "seq-from", "source": "m2", "target": "stock"},
    {"id": "c4", "conn_type": "seq-to", "source": "m2", "target": "shop"},
]

_ACTIVITY_ENTITIES = {
    "swimlane": [{"id": "desk", "label": "Desk"}],
    "action": [
        {"id": "pick", "label": "Pick", "description": "UNDRAWN remark on a step"}, {"id": "pack", "label": "Pack"},
    ],
    "note": [{"id": "n1", "text": "Drawnremark"}],
}
_ACTIVITY_LINKS = [
    {"id": "l1", "conn_type": "step-in-lane", "source": "pick", "target": "desk"},
    {"id": "l2", "conn_type": "step-in-lane", "source": "pack", "target": "desk"},
    {"id": "f1", "conn_type": "step-flow", "source": "pick", "target": "pack"},
    {"id": "o1", "conn_type": "step-note-of", "source": "n1", "target": "pick"},
]

_ORDER, _RUSH = "CLF@1790000000.PrtCl1.order", "CLF@1790000000.PrtCl2.rushorder"
_DATATYPE_ENTITIES = {"classifier": [
    {"id": _ORDER, "label": "Order", "classifier_kind": "class", "is_abstract": True,
     "role": "UNDRAWN role", "provenance": "UNDRAWN provenance", "note": "Drawnremark",
     "internal_consistency_criteria": ["UNDRAWN rule"], "external_consistency_criteria": [],
     "attributes": [{"id": "a1", "name": "number", "type": {"kind": "primitive", "name": "String"},
                     "note": "UNDRAWN attribute note", "role": "UNDRAWN attribute role"}]},
    {"id": _RUSH, "label": "RushOrder", "classifier_kind": "class", "role": "a rush",
     "internal_consistency_criteria": [], "external_consistency_criteria": []},
]}
_DATATYPE_LINKS = [{"id": "g1", "conn_type": "dt-generalization", "source": _RUSH, "target": _ORDER}]


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="/* r */", style="/* s */"))


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The three diagrams, written once for the module: no test writes."""
    repo = tmp_path_factory.mktemp("portable-structures") / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for diagram_type, artifact_id, entities, links in (
        ("sequence", SEQUENCE, _SEQUENCE_ENTITIES, _SEQUENCE_LINKS),
        ("activity", ACTIVITY, _ACTIVITY_ENTITIES, _ACTIVITY_LINKS),
        ("datatype", DATATYPE, _DATATYPE_ENTITIES, _DATATYPE_LINKS),
    ):
        created = mcp.artifact_create_diagram(
            diagram_type=diagram_type, name=diagram_type.title(), artifact_id=artifact_id,
            diagram_entities=entities, diagram_connections=links, dry_run=False, repo_root=str(repo),
        )
        assert created["wrote"] is True, created
    return repo


@pytest.fixture
def client(repo: Path) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router, entities_router)) as test_client:
            yield test_client
    finally:
        reset_state_for_test()


def _export(client: TestClient, diagram_id: str) -> tuple[str, str, dict[str, object]]:
    """The file, its picture, and its data."""
    answer = client.get(f"/api/diagrams/{diagram_id}/portable")
    assert answer.status_code == 200, answer.text
    data, picture = _DATA.search(answer.text), _PICTURE.search(answer.text)
    assert data is not None and picture is not None
    return answer.text, picture.group(1), json.loads(data.group(1))


def _held(diagram_id: str, kind: str, local: str) -> str:
    return f"{diagram_id}#{kind}/{local}"


def _strings(value: object, at: str = "") -> Iterator[tuple[str, str]]:
    """Every text in *value* with the path it sits at, as `elements/0/content`."""
    match value:
        case str():
            yield at, value
        case dict():
            for key, item in value.items():
                yield from _strings(item, f"{at}/{key}")
        case list():
            for index, item in enumerate(value):
                yield from _strings(item, f"{at}/{index}")


_SIDEBAR_FIELD = re.compile(r"^/elements/\d+/(content|metadata/\d+/value(/\d+)?)$")


def _sidebar_address(artifact_id: str) -> str:
    """Where the diagram page's sidebar reads an element (`diagramLocalIds.ts`): a held item under its diagram, one
    segment per part, since a slash in its id would end the segment; any other at its own address."""
    diagram, held, rest = artifact_id.partition("#")
    if not held:
        return f"/api/entities/{quote(artifact_id, safe='')}"
    kind, _, local = rest.partition("/")
    return f"/api/diagrams/{diagram}/entities/{kind}/{local}"


@pytest.mark.verifies("REQ@1796731524.nf1tXf0")
@pytest.mark.parametrize("diagram_id", [SEQUENCE, ACTIVITY, DATATYPE])
def test_an_own_item_carries_what_the_sidebar_shows_of_it(client: TestClient, diagram_id: str) -> None:
    """The same record the page's sidebar reads (`GET /api/entities/{id}`) is what each own item leaves with."""
    _, _, data = _export(client, diagram_id)
    own = data["elements"]  # every element these diagrams draw is their own: they bind no model element
    assert own
    for element in own:  # type: ignore[union-attr]
        served = client.get(_sidebar_address(str(element["artifact_id"])))
        assert served.status_code == 200, served.text
        assert (element["status"], element["domain"]) == (served.json()["status"], served.json()["domain"])
        if not element["metadata"]:
            assert element["content"] == exported_content(served.json()["content_text"])


@pytest.mark.parametrize("diagram_id", [SEQUENCE, ACTIVITY, DATATYPE])
def test_a_stored_field_leaves_only_where_the_sidebar_shows_it(client: TestClient, diagram_id: str) -> None:
    text, picture, data = _export(client, diagram_id)

    assert "UNDRAWN" not in picture
    misplaced = [at for at, value in _strings(data) if "UNDRAWN" in value and not _SIDEBAR_FIELD.match(at)]
    assert misplaced == []
    # What the sidebar does not show of an item at all: a classifier's consistency rules, an attribute's own fields.
    for hidden in ("UNDRAWN rule", "UNDRAWN attribute note", "UNDRAWN attribute role"):
        assert hidden not in text


def _own(data: dict[str, object], diagram_id: str, kind: str, local: str) -> dict[str, object]:
    wanted = _held(diagram_id, kind, local)
    return next(element for element in data["elements"] if element["artifact_id"] == wanted)  # type: ignore[union-attr]


def test_each_own_item_leaves_with_its_own_remarks_only(client: TestClient) -> None:
    """Which item each stored remark leaves with: the step's and the lifeline's in their bodies, the classifier's in
    its declared metadata, in the declaration's order."""
    sequence, activity, datatype = (_export(client, diagram_id)[2] for diagram_id in (SEQUENCE, ACTIVITY, DATATYPE))
    assert "UNDRAWN lifeline remark" in str(_own(sequence, SEQUENCE, "lifeline", "shop")["content"])
    assert "UNDRAWN remark on a step" in str(_own(activity, ACTIVITY, "action", "pick")["content"])
    assert "UNDRAWN" not in str(_own(activity, ACTIVITY, "action", "pack")["content"])
    order = next(element for element in datatype["elements"] if element["name"] == "Order")  # type: ignore[union-attr]
    assert order["content"] == ""
    assert [(one["field"], one["value"]) for one in order["metadata"]] == [
        ("role", "UNDRAWN role"), ("provenance", "UNDRAWN provenance"), ("note", "Drawnremark"),
    ]


@pytest.mark.parametrize("diagram_id", [SEQUENCE, ACTIVITY, DATATYPE])
def test_a_drawn_note_is_in_the_picture_and_only_with_its_own_item(client: TestClient, diagram_id: str) -> None:
    _, picture, data = _export(client, diagram_id)

    assert "Drawnremark" in picture
    assert all(_SIDEBAR_FIELD.match(at) for at, value in _strings(data) if "Drawnremark" in value)


def test_a_sequence_file_walks_its_messages_from_sender_to_receiver(client: TestClient) -> None:
    _, picture, data = _export(client, SEQUENCE)

    relations = {(r["artifact_id"], r["source"], r["target"], r["directed"]) for r in data["relations"]}  # type: ignore[union-attr]
    def lifeline(local: str) -> str:
        return _held(SEQUENCE, "lifeline", local)

    def message(local: str) -> str:
        return _held(SEQUENCE, "message", local)

    arrows = {relation for relation in relations if "#message/" in relation[0]}
    assert arrows == {
        (message("m1"), lifeline("shop"), lifeline("stock"), True),
        (message("m2"), lifeline("stock"), lifeline("shop"), True),
    }
    placements = {
        (r["conn_type"], r["source"], r["target"]) for r in data["relations"]  # type: ignore[union-attr]
        if r["conn_type"] in {"seq-from", "seq-to"}
    }
    assert placements == {
        ("seq-from", message("m1"), lifeline("shop")), ("seq-to", message("m1"), lifeline("stock")),
        ("seq-from", message("m2"), lifeline("stock")), ("seq-to", message("m2"), lifeline("shop")),
    }, "the placements the page's sequence reading follows"
    elements = {e["artifact_id"]: e for e in data["elements"]}  # type: ignore[union-attr]
    assert set(elements) == {lifeline("shop"), lifeline("stock"), message("m1"), message("m2"), message("m3")}
    assert elements[lifeline("shop")]["attributes"] == {"participant_type": "actor"}
    assert data["diagram_entities"] == {
        "lifeline": [{"id": "shop"}, {"id": "stock"}],
        "message": [{"id": "m1"}, {"arrow": "reply", "id": "m2"}, {"arrow": "return", "id": "m3"}],
        "_connections": _SEQUENCE_LINKS,
    }
    assert picture.count('class="message"') == 3, "the reader finds each drawn message's arrow"
    assert {"shop", "stock"} <= set(re.findall(r'data-qualified-name="([^"]+)"', picture))


def test_an_activity_file_walks_its_flows_and_lists_no_note(client: TestClient) -> None:
    _, picture, data = _export(client, ACTIVITY)

    def step(local: str) -> str:
        return _held(ACTIVITY, "action", local)

    assert [(r["conn_type"], r["source"], r["target"]) for r in data["relations"]] == [  # type: ignore[union-attr]
        ("step-flow", step("pick"), step("pack")),
    ]
    assert {e["artifact_type"] for e in data["elements"]} == {"swimlane", "action"}  # type: ignore[union-attr]
    assert data["diagram_entities"] == {
        "swimlane": [{"id": "desk"}], "action": [{"id": "pick"}, {"id": "pack"}],
    }
    assert {"pick", "pack"} <= set(re.findall(r'href="arch://([^"]+)"', picture)), "the reader finds each step"


def test_a_data_type_file_shows_what_a_card_draws_and_walks_its_relations(client: TestClient) -> None:
    _, picture, data = _export(client, DATATYPE)

    elements = {e["name"]: e for e in data["elements"]}  # type: ignore[union-attr]
    assert elements["Order"]["attributes"] == {"classifier_kind": "class", "is_abstract": "yes"}
    assert elements["Order"]["summary"] == ""
    assert [(r["conn_type"], r["directed"]) for r in data["relations"]] == [("dt-generalization", True)]  # type: ignore[union-attr]
    carried = data["diagram_entities"]
    assert isinstance(carried, dict) and set(carried) == {"classifier"}
    assert sorted(item["id"] for item in carried["classifier"]) == sorted(e["artifact_id"] for e in elements.values())
    assert "plantuml-src" not in picture and "<!--" not in picture
    assert len(set(re.findall(r'data-qualified-name="([^"]+)"', picture))) >= 2, "the reader finds each card"


_READER_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "portable_structure_pictures.json"


def _picture_structure(svg: str) -> list[tuple[str, dict[str, str]]]:
    # PlantUML's class diagram uses the installed GraphViz. Geometry can change with its version.
    return [
        (element.tag, {key: value for key, value in element.attrib.items() if key in {"id", "class", "href"}
                       or key.startswith("data-")})
        for element in ET.fromstring(svg).iter()  # noqa: S314 - sanitised product output
    ]


@pytest.mark.parametrize("diagram_id", [SEQUENCE, ACTIVITY, DATATYPE])
def test_the_file_carries_its_types_reading_offer(client: TestClient, diagram_id: str) -> None:
    """What reading the type offers — what a reach follows, and whether flow is shown — as the page is told it."""
    from src.infrastructure.app_bootstrap import process_runtime_catalogs

    _, _, data = _export(client, diagram_id)
    record = s.get_repo().get_diagram(diagram_id)
    assert record is not None
    kind = process_runtime_catalogs().diagram_types.find_diagram_type(record.diagram_type)
    assert kind is not None and kind.reading is not None
    assert data["reading"] == kind.reading.as_served()


def test_the_reader_fixtures_are_what_the_exporter_writes(client: TestClient) -> None:
    """The portable reader tests consume this exact SVG and JSON pair for each diagram type."""
    exported = {}
    for kind, identifier in (("sequence", SEQUENCE), ("activity", ACTIVITY), ("datatype", DATATYPE)):
        _, picture, data = _export(client, identifier)
        data.pop("stamp")
        exported[kind] = {"picture": picture, "data": data}
    if os.environ.get("PORTABLE_STRUCTURE_FIXTURE_WRITE") == "1":
        _READER_FIXTURE.write_text(json.dumps(exported, indent=2) + "\n", encoding="utf-8")

    fixture = json.loads(_READER_FIXTURE.read_text(encoding="utf-8"))
    for kind, entry in exported.items():
        assert entry["data"] == fixture[kind]["data"]
        assert _picture_structure(str(entry["picture"])) == _picture_structure(fixture[kind]["picture"])
