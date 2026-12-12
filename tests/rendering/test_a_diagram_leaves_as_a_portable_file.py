"""A stored diagram leaves as one portable file: its picture, what it draws, and nothing the reader may not take.

Over the product's own path: a model written with the authoring tools, drawn by PlantUML, and the file asked
for at its address (`GET /api/diagrams/{id}/portable`). The reader's bundle is the GUI build's; a stand-in is
handed in here, because what is under test is what the server puts around it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.schema import SCHEMATA_DIR, clear_schema_cache
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope, reading_with
from src.domain.diagrams.portable_reading import DRAWN_RELATIONS_ONLY, PortableStamp
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.picture_reading.portable_export import portable_reading
from src.infrastructure.picture_reading.portable_file import ReaderBundle
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _portable
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.rest.routers.picture_reads import picture_sources
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_BUNDLE = ReaderBundle(script="/* the reader */", style="/* its style */")
_DATA = re.compile(r'<script type="application/json" id="pr-data">(.*?)</script>', re.DOTALL)


@contextmanager
def _served(model: RenderedModel) -> Iterator[TestClient]:
    clear_schema_cache()
    s.init_state(ArtifactRepository(shared_artifact_index([model.repo]), scope=UNRESTRICTED), model.repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as client:
            yield client
    finally:
        reset_state_for_test()
        clear_schema_cache()


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: _BUNDLE)


def _export(model: RenderedModel, scene: str) -> tuple[str, dict[str, object]]:
    with _served(model) as client:
        answer = client.get(f"/api/diagrams/{model.scenes[scene].path.stem}/portable")
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("text/html")
    assert answer.headers["content-disposition"].startswith("attachment;")
    assert answer.headers["cache-control"] == "no-store"
    found = _DATA.search(answer.text)
    assert found is not None
    return answer.text, json.loads(found.group(1))


def test_the_file_holds_each_drawn_element_with_its_name_type_and_summary(rendered_model: RenderedModel) -> None:
    _, data = _export(rendered_model, "top-to-bottom")

    elements = {element["artifact_id"]: element for element in data["elements"]}  # type: ignore[union-attr]
    assert set(rendered_model.ids.values()) <= set(elements)
    check = elements[rendered_model.ids["check"]]
    assert (check["name"], check["artifact_type"]) == ("Check Stock", "function")
    assert check["summary"] == "Summary for Check Stock"


def test_the_file_holds_the_stored_attributes(rendered_model: RenderedModel) -> None:
    schemata = rendered_model.repo / SCHEMATA_DIR
    schemata.mkdir(parents=True, exist_ok=True)
    (schemata / "attributes.function.schema.json").write_text(json.dumps(
        {"type": "object", "properties": {"risk_score": {"type": "integer"}, "team": {"type": "string"}}},
    ), encoding="utf-8")
    clear_schema_cache()
    written = mcp.artifact_edit_entity(
        artifact_id=rendered_model.ids["ship"], properties={"risk_score": 5, "team": "Dispatch"}, dry_run=False,
        repo_root=str(rendered_model.repo),
    )
    assert written["wrote"], written

    _, data = _export(rendered_model, "top-to-bottom")

    ship = next(e for e in data["elements"] if e["artifact_id"] == rendered_model.ids["ship"])  # type: ignore[union-attr]
    assert ship["attributes"] == {"risk_score": "5", "team": "Dispatch"}


@pytest.mark.verifies("REQ@1796731524.nf1tXf0")
def test_reach_is_over_the_drawn_relations_only_and_the_file_says_so(rendered_model: RenderedModel) -> None:
    """XC10, XC11: a relation the model holds between two drawn elements, which the diagram does not draw."""
    added = mcp.artifact_add_connection(
        source_entity=rendered_model.ids["broker"], connection_type="archimate-serving",
        target_entity=rendered_model.ids["billing"], dry_run=False, repo_root=str(rendered_model.repo),
    )
    assert added["wrote"], added

    text, data = _export(rendered_model, "top-to-bottom")

    relations = {relation["artifact_id"] for relation in data["relations"]}  # type: ignore[union-attr]
    assert relations, "the picture draws relations, and the file walks them"
    assert str(added["artifact_id"]) not in relations
    assert DRAWN_RELATIONS_ONLY.split(".")[0] in text
    assert all(isinstance(relation["directed"], bool) for relation in data["relations"])  # type: ignore[union-attr]


def test_a_view_file_carries_the_reading_a_view_of_the_model_offers(rendered_model: RenderedModel) -> None:
    """The reader offers flow where the type does, as the page is told it, and not on every type."""
    from src.domain.diagrams.reading_offer import ALONG_DRAWN_RELATIONS

    _, data = _export(rendered_model, "top-to-bottom")

    assert data["reading"] == ALONG_DRAWN_RELATIONS.as_served()


def test_association_is_walked_both_ways(rendered_model: RenderedModel) -> None:
    _, data = _export(rendered_model, "top-to-bottom")

    by_type = {relation["conn_type"]: relation["directed"] for relation in data["relations"]}  # type: ignore[union-attr]
    assert by_type["archimate-association"] is False
    assert by_type["archimate-serving"] is True


_TYPE_LINE = "diagram-type: archimate-layered"


def _restated(model: RenderedModel, scene: str, old: str, new: str) -> str:
    path = model.scenes[scene].path
    path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    return path.stem


@pytest.mark.parametrize("diagram_type", ["bowtie", "control-structure", "gsn", "matrix", "not-a-type"])
def test_a_type_the_allow_list_does_not_name_is_refused(rendered_model: RenderedModel, diagram_type: str) -> None:
    """XC1: refused on the name, whatever the registry would say about the type."""
    stem = _restated(rendered_model, "groupings", "diagram-type: archimate-layered", f"diagram-type: {diagram_type}")

    with _served(rendered_model) as client:
        answer = client.get(f"/api/diagrams/{stem}/portable")

    assert answer.status_code in (403, 422), answer.text
    assert "pr-data" not in answer.text


def test_a_classification_above_what_may_be_taken_out_is_refused(rendered_model: RenderedModel) -> None:
    """XC2: no store is reachable here, so nothing above publishable leaves."""
    stem = _restated(rendered_model, "groupings", _TYPE_LINE, f"tlp: TLP:AMBER\n{_TYPE_LINE}")
    assert parse_diagram_file(rendered_model.scenes["groupings"].path).frontmatter.get("tlp") == "TLP:AMBER"

    with _served(rendered_model) as client:
        answer = client.get(f"/api/diagrams/{stem}/portable")

    assert answer.status_code == 403, answer.text


def test_a_publishable_classification_is_the_files_marking(rendered_model: RenderedModel) -> None:
    _restated(rendered_model, "groupings", _TYPE_LINE, f"tlp: TLP:GREEN\n{_TYPE_LINE}")

    text, data = _export(rendered_model, "groupings")

    assert data["classification"] == "TLP:GREEN"
    assert '<p class="pr-marking">TLP:GREEN</p>' in text


def test_an_element_the_reader_may_not_read_carries_no_facts(rendered_model: RenderedModel) -> None:
    """XC3: the facts come through the reader's scope; a withheld element is only what the picture draws."""
    withheld = VisibilityScope.of([
        Readable("engagement", "entity", types_withheld=frozenset({"function"})),
        Readable("engagement", "connection"), Readable("engagement", "diagram"),
    ])
    scene = rendered_model.scenes["top-to-bottom"]
    with _served(rendered_model):
        record = s.get_repo().get_diagram(Path(scene.path).stem)
        assert record is not None
        with reading_with(lambda: withheld):
                reading = portable_reading(
                picture_sources(process_runtime_catalogs()), record, scene.path.read_text(encoding="utf-8"),
                statement=None, offer=None, diagram_entities={}, classification=None,
                stamp=PortableStamp("2026-12-08T00:00:00Z", "ENG-PIC", "0.14.0", None, None),
            )

    carried = {element.artifact_id for element in reading.elements}
    functions = {rendered_model.ids[name] for name in ("check", "ship", "bill")}
    assert carried and not carried & functions
    assert not {end for r in reading.relations for end in (r.source, r.target)} & functions
