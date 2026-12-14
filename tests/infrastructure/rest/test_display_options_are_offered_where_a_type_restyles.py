"""A diagram's display options offer colouring and printing by attribute only where its type can draw them.

Both restyle the line that declares a drawn element by its alias (`diagram_reading_lens`). An ArchiMate view
declares its elements that way; an activity diagram draws steps that declare none, so on an activity diagram
the options were offered and changed nothing. Whether a type can be read like this is its own declaration
(`DiagramTypeModule.restyles_by_attribute`), served with its other capabilities and read by the attribute
panel, rather than a condition in any one view.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.application.viewpoints import diagram_attribute_panel
from src.application.viewpoints.diagram_attribute_panel import DiagramAttributeOffers
from src.domain.diagrams.type_capabilities import served_capabilities
from src.domain.ontology_representation.artifact_types import DiagramRecord
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.viewpoints import _attribute_panel
from src.infrastructure.rest.routers.viewpoints._freshness import fresh_viewpoints_runtime_catalogs_dependency
from tests.support.api_app import build_api_app


class TestTheDeclaration:
    def test_an_archimate_view_restyles_and_the_types_without_alias_declarations_do_not(self) -> None:
        ontology = process_runtime_catalogs().ontology

        assert ontology.restyles_by_attribute("archimate-layered")
        assert ontology.restyles_by_attribute("archimate-motivation")
        for kind in ("activity", "sequence", "c4-container", "datatype", "gsn", "no-such-type"):
            assert not ontology.restyles_by_attribute(kind), kind

    def test_the_catalogue_and_the_served_capabilities_answer_what_the_module_declares(self) -> None:
        catalogs = process_runtime_catalogs()
        for key, module in catalogs.module_catalog.all_diagram_types().items():
            assert catalogs.ontology.restyles_by_attribute(str(module.name)) is module.restyles_by_attribute
            assert served_capabilities(key, module)["restyles_by_attribute"] is module.restyles_by_attribute


_PLACED = ("ACT@1.a.step", "ACT@1.b.step")


class _Registry:
    def get_entity(self, artifact_id: str) -> object:
        return f"entity:{artifact_id}"


class _Repo:
    def __init__(self, record: DiagramRecord) -> None:
        self._record = record

    def get_diagram(self, artifact_id: str) -> DiagramRecord | None:
        return self._record if artifact_id == self._record.artifact_id else None


@pytest.fixture
def panel_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    """The attribute panel route, over one stored diagram of a given type; answers the entities it offered."""
    given: list[tuple[object, ...]] = []

    def _offers(entities: object, repo_root: Path, **catalogues: object) -> DiagramAttributeOffers:
        given.append(tuple(entities))  # type: ignore[arg-type]
        return DiagramAttributeOffers(shared=(), types=(), drawn=len(given[-1]), disputed=())

    monkeypatch.setattr(diagram_attribute_panel, "offers_for_diagram", _offers)
    monkeypatch.setattr(_attribute_panel, "_can_explain", lambda record, root, catalogs: False)
    monkeypatch.setattr(s, "maybe_engagement_root", lambda: tmp_path)
    monkeypatch.setattr(s, "get_write_deps", lambda catalogs: (tmp_path, _Registry(), object()))
    router = APIRouter()
    _attribute_panel.register_attribute_panel_route(router)
    app = build_api_app(router)
    catalogs = process_runtime_catalogs()
    app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: catalogs

    def ask(diagram_type: str) -> tuple[tuple[object, ...] | None, dict]:
        record = DiagramRecord(
            artifact_id="DIA@1.x.fixture", name="Fixture", version="0.1.0", status="active",
            artifact_type="diagram", diagram_type=diagram_type, path=tmp_path / "fixture.puml",
            extra={"entity-ids-used": list(_PLACED)},
        )
        monkeypatch.setattr(s, "get_repo", lambda: _Repo(record))
        with TestClient(app) as client:
            response = client.get(f"/api/diagrams/{record.artifact_id}/attribute-panel")
        assert response.status_code == 200, response.text
        return (given[-1] if given else None), response.json()

    yield ask


def test_an_activity_diagram_is_offered_no_attribute_and_still_counts_what_it_draws(panel_for) -> None:
    offered, panel = panel_for("activity")
    assert offered is None
    assert panel["restyles_by_attribute"] is False
    assert panel["types"] == [] and panel["shared"] == []
    assert panel["drawn"] == len(_PLACED)


def test_an_archimate_view_is_offered_the_attributes_of_what_it_draws(panel_for) -> None:
    offered, panel = panel_for("archimate-layered")
    assert offered == tuple(f"entity:{one}" for one in _PLACED)
    assert panel["restyles_by_attribute"] is True
