"""A portable file shows what the diagram page's sidebar shows of a selected element.

A selected element in the file showed its name, type, one-line summary and attributes; the sidebar shows its
whole body, its status and domain, and what a step is bound to in the model. An activity step showed nothing
but the reading. Over the product's own path — written with the authoring tools, drawn by PlantUML, the file
asked for at its address — these hold acceptance criteria AC1 to AC5 of the change; the reader's side (AC6,
AC7) is held by `tools/gui/src/portableReader/readerPanel.test.ts`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope, reading_with
from src.diagram_types.activity._portable import ACTIVITY_PORTABLE_CONTENTS
from src.domain.diagrams.portable_reading import (
    PortableElement,
    PortableReading,
    PortableStamp,
    exported_content,
    exported_metadata,
)
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.picture_reading.portable_export import portable_reading
from src.infrastructure.picture_reading.portable_file import ReaderBundle, portable_file, reading_json
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _portable
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.rest.routers.picture_reads import picture_sources
from tests.support.api_app import build_api_app
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_DATA = re.compile(r'<script type="application/json" id="pr-data">(.*?)</script>', re.DOTALL)

ACTIVITY = "ACT@1790000000.PrtSb1.pricing"
SERVICE = "FN@1790000000.PrtSb2.price-the-order"
OFFICE = "BA@1790000000.PrtSb3.settlement-office"
EVIDENCE = "Computed in `src/pricing.py`, which rounds per line."
HIDDEN_NOTE = "WITHHELD actor remark"

_STEPS = {
    "swimlane": [{"id": "shop", "label": "Shop"}],
    "action": [{"id": "price", "label": "Price the order"}, {"id": "settle", "label": "Settle"}],
}
_FLOWS = [
    {"id": "f1", "conn_type": "step-flow", "source": "price", "target": "settle"},
    {"id": "l1", "conn_type": "step-in-lane", "source": "price", "target": "shop"},
    {"id": "l2", "conn_type": "step-in-lane", "source": "settle", "target": "shop"},
]


def _binding(step: str, target: str) -> dict[str, object]:
    return {"id": f"bind-{step}", "subject": {"kind": "entity", "id": step},
            "correspondence_kind": "represents", "target": {"entity_id": target}}


@pytest.fixture(autouse=True)
def _a_built_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_portable, "reader_bundle", lambda: ReaderBundle(script="void 0", style=""))


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A function with a body and properties, an actor, and a step bound to each: written once, no test writes."""
    repo = tmp_path_factory.mktemp("portable-sidebar") / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for artifact_type, artifact_id, name, notes, properties in (
        ("function", SERVICE, "Price the order", EVIDENCE, {"Owner": "Pricing team"}),
        ("business-actor", OFFICE, "Settlement Office", HIDDEN_NOTE, None),
    ):
        created = mcp.artifact_create_entity(
            artifact_type=artifact_type, artifact_id=artifact_id, name=name, summary=f"{name}, summarised.",
            notes=notes, properties=properties, status="active", dry_run=False, repo_root=str(repo),
        )
        assert created["wrote"] is True, created
    created = mcp.artifact_create_diagram(
        diagram_type="activity", name="Pricing", artifact_id=ACTIVITY, diagram_entities=_STEPS,
        diagram_connections=_FLOWS, bindings=[_binding("price", SERVICE), _binding("settle", OFFICE)],
        dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"] is True, created
    return repo


@pytest.fixture
def client(repo: Path) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as test_client:
            yield test_client
    finally:
        reset_state_for_test()


#: A reader whose scope withholds business actors and admits the rest. A request reads with its reader's
#: scope (`reading_with`), whatever the repository was constructed with.
_WITHOUT_ACTORS = VisibilityScope.of((
    Readable("engagement", "entity", types_withheld=frozenset({"business-actor"})),
    Readable("engagement", "diagram"), Readable("engagement", "connection"),
))


def _exported(client: TestClient) -> tuple[str, dict[str, dict[str, object]]]:
    """The file, and its elements by their id within the diagram."""
    answer = client.get(f"/api/diagrams/{ACTIVITY}/portable")
    assert answer.status_code == 200, answer.text
    found = _DATA.search(answer.text)
    assert found is not None
    elements = json.loads(found.group(1))["elements"]
    return answer.text, {str(element["artifact_id"]).rpartition("/")[2]: element for element in elements}


def _bound(element: dict[str, object]) -> list[dict[str, object]]:
    correspondences = element["correspondences"]
    assert isinstance(correspondences, list)
    return correspondences


def test_ac3_a_bound_step_lists_what_it_represents(client: TestClient) -> None:
    _, elements = _exported(client)
    [correspondence] = _bound(elements["price"])
    assert correspondence["kind"] == "represents"
    bound = correspondence["element"]
    assert isinstance(bound, dict)
    assert bound["artifact_id"] == SERVICE and bound["name"] == "Price the order"


def test_ac1_the_bound_element_carries_its_body_without_the_properties_table(client: TestClient) -> None:
    _, elements = _exported(client)
    bound = _bound(elements["price"])[0]["element"]
    assert isinstance(bound, dict)
    content = str(bound["content"])
    assert EVIDENCE in content and "Price the order, summarised." in content
    assert "## Properties" not in content and "Pricing team" not in content
    assert bound["attributes"] == {"Owner": "Pricing team"}, "the table's values still leave, as attributes"


def test_ac2_the_bound_element_carries_its_status_and_domain(client: TestClient) -> None:
    _, elements = _exported(client)
    bound = _bound(elements["price"])[0]["element"]
    assert isinstance(bound, dict)
    assert (bound["status"], bound["domain"]) == ("active", "common")


def test_ac4_a_reader_who_may_not_read_a_bound_element_gets_no_file(client: TestClient) -> None:
    """The repository hides a diagram that binds what its reader may not read, so nothing is exported."""
    with reading_with(lambda: _WITHOUT_ACTORS):
        answer = client.get(f"/api/diagrams/{ACTIVITY}/portable")
    assert answer.status_code == 404
    assert "Settlement Office" not in answer.text and HIDDEN_NOTE not in answer.text


def test_ac4_failure_mode_a_binding_the_scope_cannot_resolve_leaves_nothing(client: TestClient) -> None:
    """Behind that: the export resolves each binding through the reader's scope, and leaves out one it cannot —
    withheld, or naming nothing — whole, while the rest still leave."""
    record = s.get_repo().get_diagram(ACTIVITY)
    assert record is not None
    with reading_with(lambda: _WITHOUT_ACTORS):
        reading = portable_reading(
            picture_sources(process_runtime_catalogs()), record, record.path.read_text(encoding="utf-8"),
            statement=ACTIVITY_PORTABLE_CONTENTS, offer=None, diagram_entities=_STEPS, classification=None,
            stamp=PortableStamp("2026-12-17T00:00:00Z", "ENG-T", "0.14.1", None, None),
        )
    by_step = {element.artifact_id.rpartition("/")[2]: element for element in reading.elements}
    assert by_step["settle"].correspondences == ()
    assert [item.element.artifact_id for item in by_step["price"].correspondences] == [SERVICE]
    assert "Settlement Office" not in reading_json(reading) and HIDDEN_NOTE not in reading_json(reading)


def test_ac4_the_same_binding_leaves_for_a_reader_who_may_read_it(client: TestClient) -> None:
    _, elements = _exported(client)
    assert [item["element"]["artifact_id"] for item in _bound(elements["settle"])] == [OFFICE]  # type: ignore[index]


_TABLE = "## Properties\n\n| Attribute | Value |\n|---|---|\n| Owner | Pricing |"


@pytest.mark.parametrize(("stored", "carried"), [
    (f"## Price\n\nSummarised.\n\n{_TABLE}\n\n## Notes\n\nEvidence.",
     "## Price\n\nSummarised.\n\n## Notes\n\nEvidence."),
    (f"## Price\n\nSummarised.\n\n{_TABLE}\n", "## Price\n\nSummarised."),
    ("## Price\n\nNo table at all.\n", "## Price\n\nNo table at all."),
    ("", ""),
], ids=["a section follows the table", "the table is last", "no table", "no body"])
def test_ac5_what_of_a_body_leaves_is_decided_in_one_place(stored: str, carried: str) -> None:
    assert exported_content(stored) == carried


def test_failure_mode_a_malformed_bindings_block_binds_nothing_and_the_file_still_leaves(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    record = s.get_repo().get_diagram(ACTIVITY)
    assert record is not None
    malformed = replace(record, extra={**record.extra, "bindings": {"not": "a list"}})
    monkeypatch.setattr(type(s.get_repo()), "get_diagram", lambda _self, _id: malformed)
    _, elements = _exported(client)
    assert all(_bound(element) == [] for element in elements.values())


def test_failure_mode_a_body_cannot_end_the_element_it_is_written_into() -> None:
    """AC6 on the writer's side: stored text holding markup stays data inside the file's JSON."""
    hostile = "</script><script>alert(1)</script><img src=x onerror=alert(2)>"
    element = PortableElement(
        artifact_id="FN@1.x.y", name=hostile, artifact_type="function", summary="", attributes={},
        display_alias="FN_x", content=hostile,
    )
    reading = PortableReading(
        diagram_id="ACT@1.x.y", diagram_name="d", diagram_type="activity", classification=None,
        stamp=PortableStamp("2026-12-17T00:00:00Z", "ENG-T", "0.14.1", None, None),
        elements=(element,), relations=(), diagram_entities={}, reading=None,
    )
    written = portable_file(reading, "<svg/>", ReaderBundle(script="void 0", style=""))
    data = _DATA.search(written)
    assert data is not None and "<" not in data.group(1)
    assert json.loads(data.group(1))["elements"][0]["content"] == hostile


@pytest.mark.parametrize(("stored", "carried"), [
    ({"role": "Placed", "tags": ["core", 3, "billing"], "note": 7, "provenance": {"nested": "x"}},
     [("role", "Placed"), ("tags", ("core", "billing")), ("note", "7")]),
    ({}, []),
    ({"role": True}, [("role", True)]),
], ids=["text, a list of text and a number; a mapping leaves nothing", "nothing stored", "a flag"])
def test_failure_mode_only_declared_metadata_leaves_and_only_as_text_flag_or_list(
    stored: dict[str, object], carried: list[tuple[str, object]],
) -> None:
    declared = (("role", "summary"), ("provenance", "text"), ("tags", "tags"), ("note", "notes"))
    exported = exported_metadata(declared, {**stored, "internal_consistency_criteria": ["undeclared"]})
    assert [(one.field, one.value) for one in exported] == carried
