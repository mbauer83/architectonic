"""A lensed download and a lensed display render the *same* body.

The reader's architectural decision about the ad-hoc reading lens is that nothing is persisted: the
choice lives for a visit, so the rendered bytes *are* the display. That makes "export what I am looking
at" a property rather than a feature — and a property with a specific way of failing. Two addresses
serve an image of one diagram, and if each assembles the lens for itself the export becomes a second
opinion about the display, agreeing today and drifting on the first change to either.

So this is an HTTP-level test on both routes, capturing what each hands the renderer. A unit test of
the lens cannot see it: `apply_reading_lens` is not the thing that could disagree — the two *callers*
are. The renderer is the only thing stubbed, because the question is what it was given.

It also holds the two refusals that make the lens a reading:

* **A lensed request never serves the file on disk.** That file is the authored diagram, which is
  exactly what a lensed request is not asking for. Serving it would answer a colouring request with an
  uncoloured picture and a 200.
* **A lensless request still does.** The lens must not cost every ordinary view a PlantUML run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram
from src.domain.ontology_representation.artifact_types import DiagramRecord, EntityRecord
from src.domain.ontology_representation.profile_registry import ProfileRegistry
from src.domain.ontology_representation.specializations import SpecializationCatalog
from src.domain.viewpoints.viewpoint_condition_validation import RegistrySnapshot
from src.infrastructure.rendering.diagram_legend_for_reading import archimate_reading_legend
from src.infrastructure.rendering.laid_out_rendering import AS_DRAWN
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams import _serving
from src.infrastructure.rest.routers.viewpoints._freshness import (
    fresh_viewpoints_runtime_catalogs_dependency,
)
from tests.support.api_app import build_api_app

_ID = "ARC@1.x.lens-fixture"
_BODY = """@startuml lens-fixture
rectangle "Alpha" <<capability>> as CAP_a
@enduml
"""


def _entity() -> EntityRecord:
    return EntityRecord(
        artifact_id="APP@1",
        artifact_type="capability",
        name="Alpha",
        version="0.1.0",
        status="active",
        domain="business",
        subdomain="",
        path=Path("e.md"),
        keywords=(),
        extra={},
        content_text="",
        display_blocks={},
        display_label="Alpha",
        display_alias="CAP_a",
        specializations=(),
        attributes={"risk_score": 7},
    )


class _Connections:
    """The catalogue's one question, asked whole by the legend and per type by the picture: how each relationship
    is drawn."""

    _NOTATIONS = {"archimate-realization": {"line": "dashed", "source": "none", "target": "hollow-triangle"}}

    def all_relation_notations(self) -> dict[str, dict[str, str]]:
        return self._NOTATIONS

    def relation_notation(self, conn_type: str) -> dict[str, str]:
        return self._NOTATIONS.get(conn_type, {})


class _Ontology:
    @staticmethod
    def all_entity_types() -> dict[str, object]:
        return {}

    @staticmethod
    def finishes_relation_notation(diagram_type: str) -> bool:
        """No: both routes draw the same picture either way, and this one is about the body they draw it from."""
        del diagram_type
        return False

    @staticmethod
    def picture_finish(diagram_type: str) -> None:
        """None: an ArchiMate view's picture is finished in its relations' notation, not in one of its own."""
        del diagram_type

    @staticmethod
    def reading_legend(diagram_type: str, drawn: DrawnDiagram) -> DiagramLegend:
        """An ArchiMate view's answer, which is what this fixture's body is: the legend is its type's to give."""
        del diagram_type
        return archimate_reading_legend(drawn)


class _Catalogs:
    connections = _Connections()
    # Empty, because the lens under test colours by a *continuous* attribute: the palette lookup
    # runs and finds nothing, which is the ramp answer. They are here so the route can ask the
    # question at all — it now resolves "palette or ramp" from the attribute panel rather than from
    # the criteria snapshot, so both consumers get one answer.
    specializations = SpecializationCatalog()
    profiles = ProfileRegistry.empty()
    # The legend asks the ontology what a reader calls each element type, where the type's own name
    # is not it. No type here declares one, which is the ordinary answer — the stub carries the
    # accessor so the route can ask.
    ontology = _Ontology()


class _Repo:
    def __init__(self, record: DiagramRecord) -> None:
        self._record = record
        self.repo_roots = ()

    def get_diagram(self, artifact_id: str) -> DiagramRecord | None:
        return self._record if artifact_id == _ID else None

    def get_entity(self, artifact_id: str) -> None:
        return None

    def get_connection(self, artifact_id: str) -> None:
        return None

    def find_connections_for(self, entity_id: str, **kwargs: object) -> list:
        return []


@pytest.fixture
def rendered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, list[str]]]:
    """A client over both serving routes, capturing every body handed to a renderer."""
    catalog = tmp_path / "diagram-catalog" / "diagrams"
    catalog.mkdir(parents=True)
    source = catalog / f"{_ID}.puml"
    source.write_text(f"---\nartifact_id: {_ID}\n---\n{_BODY}", encoding="utf-8")
    # The generated declarations the body's stereotypes resolve against. Without them a legend has
    # nothing to say about `<<capability>>` and correctly emits no block at all — which is right, and
    # would make the assertions below pass for the wrong reason.
    (catalog.parent / "_archimate-stereotypes.puml").write_text(
        "skinparam rectangle<<capability>> {\n  BackgroundColor #EFBD5D\n  RoundCorner 14\n}\n",
        encoding="utf-8",
    )
    image = tmp_path / "diagram-catalog" / "rendered" / f"{_ID}.svg"
    image.parent.mkdir(parents=True)
    image.write_text("<svg>the authored diagram</svg>", encoding="utf-8")

    record = DiagramRecord(
        artifact_id=_ID,
        name="Lens Fixture",
        version="0.1.0",
        status="active",
        artifact_type="diagram",
        diagram_type="archimate",
        path=source,
        extra={},
    )
    seen: dict[str, list[str]] = {
        "svg": [], "bytes": [], "svg_restyler": [], "bytes_restyler": [], "svg_finishing": [], "bytes_finishing": [],
    }

    monkeypatch.setattr(s, "maybe_engagement_root", lambda: tmp_path)
    monkeypatch.setattr(s, "get_repo", lambda: _Repo(record))
    monkeypatch.setattr(s, "get_write_deps", lambda catalogs: (tmp_path, object(), object()))
    monkeypatch.setattr(
        "src.infrastructure.picture_reading.lensed_reading.resolve_placed_entities",
        lambda extra, registry: [_entity()],
    )
    monkeypatch.setattr(
        "src.application.viewpoints.placed_occurrences.resolve_placed_connections",
        lambda extra, registry: [],
    )
    monkeypatch.setattr(
        "src.infrastructure.picture_reading.lensed_reading.configured_registry_snapshot",
        lambda catalogs, roots: RegistrySnapshot(
            known_entity_types=frozenset({"capability"}),
            known_connection_types=frozenset(),
            known_specialization_slugs=frozenset(),
            entity_attribute_types={"risk_score": "integer"},
            connection_attribute_types={},
            entity_attribute_enums={},
            connection_attribute_enums={},
            symmetric_connection_types=frozenset(),
        ),
    )

    def _svg(
        body: str,
        root: Path,
        diagram_type: str | None = None,
        *,
        restyle_prepared: Callable[[str], str] | None = None,
        finishing: object = None,
    ) -> tuple[str, list[str]]:
        seen["svg"].append(body)
        seen["svg_finishing"].append(finishing)  # type: ignore[arg-type]
        seen["svg_restyler"].append(restyle_prepared)  # type: ignore[arg-type]
        return "<svg>rendered</svg>", []

    def _bytes(
        body: str,
        root: Path,
        fmt: str,
        diagram_type: str | None,
        *,
        restyle_prepared: Callable[[str], str] | None = None,
        finishing: object = None,
    ) -> tuple[bytes, str, list[str]]:
        seen["bytes"].append(body)
        seen["bytes_finishing"].append(finishing)  # type: ignore[arg-type]
        seen["bytes_restyler"].append(restyle_prepared)  # type: ignore[arg-type]
        return b"rendered", "image/png", []

    monkeypatch.setattr("src.infrastructure.rendering.diagram_builder.render_puml_svg", _svg)
    monkeypatch.setattr("src.infrastructure.picture_reading.lensed_reading.render_puml_svg", _svg)
    monkeypatch.setattr("src.infrastructure.rendering.puml_runtime.render_puml_bytes", _bytes)

    router = APIRouter()
    router.include_router(_serving.router)
    app = build_api_app(router)
    app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = lambda: _Catalogs()
    with TestClient(app) as client:
        seen["client"] = client  # type: ignore[assignment]
        yield seen


def _get(rendered: dict, path: str, **params: object):
    return rendered["client"].get(path, params=params)  # type: ignore[index]


_LENS = {"colour_by": "risk_score", "print": ["risk_score"], "legend": "true"}


class TestTheExportIsTheDisplay:
    def test_both_routes_render_the_same_body(self, rendered: dict) -> None:
        assert _get(rendered, f"/api/diagrams/{_ID}/svg", **_LENS).status_code == 200
        assert _get(rendered, f"/api/diagrams/{_ID}/download", format="png", **_LENS).status_code == 200

        assert rendered["svg"] == rendered["bytes"]
        # The diagram states nothing to finish its picture with; both ask the same owner whether there is anything.
        assert rendered["svg_finishing"] == rendered["bytes_finishing"] == [AS_DRAWN]

    def test_both_routes_agree_about_turning_the_element_kinds_down(self, rendered: dict) -> None:
        """Muting reaches the renderer as a restyler rather than inside the body, so "the export is
        the display" has to be asserted over that too — the bodies could match while only one of them
        was muted, and the export would then be a second opinion about the picture."""
        muted = {**_LENS, "element_kind_colouring": "dim"}
        assert _get(rendered, f"/api/diagrams/{_ID}/svg", **muted).status_code == 200
        assert _get(rendered, f"/api/diagrams/{_ID}/download", format="png", **muted).status_code == 200

        assert rendered["svg_restyler"][0] is not None
        assert rendered["bytes_restyler"][0] is not None

    def test_neither_route_restyles_when_the_kinds_are_kept(self, rendered: dict) -> None:
        """So the muting cannot be asserted by a test that would pass however it was wired."""
        assert _get(rendered, f"/api/diagrams/{_ID}/svg", **_LENS).status_code == 200
        assert _get(rendered, f"/api/diagrams/{_ID}/download", format="png", **_LENS).status_code == 200

        assert rendered["svg_restyler"] == [None]
        assert rendered["bytes_restyler"] == [None]

    def test_the_rendered_body_actually_carries_the_lens(self, rendered: dict) -> None:
        """Otherwise the two could agree by both doing nothing."""
        _get(rendered, f"/api/diagrams/{_ID}/svg", **_LENS)

        assert "risk_score: 7" in rendered["svg"][0]
        assert "#back:" in rendered["svg"][0]
        # The legend is part of the picture, so it has to be part of what the export renders — the
        # whole reason it is a PlantUML block rather than HTML beside the image.
        assert "legend bottom" in rendered["svg"][0]

    def test_a_legend_alone_is_still_a_reading(self, rendered: dict) -> None:
        """It changes the picture and nothing else can add it, so it must not be served from the
        image on disk — which is the authored diagram, legend-free."""
        response = _get(rendered, f"/api/diagrams/{_ID}/svg", legend="true")

        assert response.text == "<svg>rendered</svg>"
        assert "legend bottom" in rendered["svg"][0]


class TestWhatEachRequestIsServed:
    def test_a_lensed_display_never_serves_the_image_on_disk(self, rendered: dict) -> None:
        response = _get(rendered, f"/api/diagrams/{_ID}/svg", **_LENS)

        assert response.text == "<svg>rendered</svg>"
        assert len(rendered["svg"]) == 1

    def test_a_lensless_display_serves_the_image_on_disk(self, rendered: dict) -> None:
        """A lens must not cost every ordinary view a PlantUML run."""
        response = _get(rendered, f"/api/diagrams/{_ID}/svg")

        assert response.text == "<svg>the authored diagram</svg>"
        assert rendered["svg"] == []

    def test_a_lensed_download_is_still_an_attachment(self, rendered: dict) -> None:
        response = _get(rendered, f"/api/diagrams/{_ID}/download", format="png", **_LENS)

        assert response.headers["content-disposition"] == f'attachment; filename="{_ID}.png"'
        assert response.headers["content-type"] == "image/png"

    def test_a_lensless_download_serves_the_file_on_disk(self, rendered: dict) -> None:
        response = _get(rendered, f"/api/diagrams/{_ID}/download", format="svg")

        assert response.text == "<svg>the authored diagram</svg>"
        assert rendered["bytes"] == []
