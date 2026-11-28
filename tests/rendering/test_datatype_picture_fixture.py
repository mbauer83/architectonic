"""The data-type picture the canvas reads is the one the renderer draws: the pair is held to one fixture.

`tests/fixtures/datatype_picture.json` holds a data-type diagram with every classifier kind the ontology declares,
attributes and literals, a package holding two classifiers, every binary relation, an n-ary association with an
association class, and the SVG PlantUML draws for it through the data-type module. This test holds the fixture to
the renderer and the bundled PlantUML; the canvas's reader
(`tools/gui/src/ui/diagram-types/datatype/__tests__/datatypePicture.test.ts`) reads the same SVG, so a renderer that
draws something the reader does not expect (or the reverse) fails there.

    DATATYPE_PICTURE_WRITE=1 uv run pytest tests/rendering/test_datatype_picture_fixture.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.datatype.renderer import DatatypePumlRenderer
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "datatype_picture.json"


def _attr(attr_id: str, name: str, type_name: str = "String") -> dict[str, object]:
    return {"id": attr_id, "name": name, "type": type_name}


_ENTITIES: dict[str, Any] = {
    "classifier": [
        {"id": "art", "label": "Artifact", "classifier_kind": "class", "is_abstract": True,
         "attributes": [_attr("a1", "artifact_id", "ArtifactId"), _attr("a2", "name"), _attr("a3", "status")],
         "identity": ["a1"]},
        {"id": "dia", "label": "Diagram", "classifier_kind": "class", "attributes": [_attr("d1", "puml")]},
        {"id": "fm", "label": "Frontmatter", "classifier_kind": "datatype", "attributes": [_attr("f1", "keywords")]},
        {"id": "aid", "label": "ArtifactId", "classifier_kind": "primitive"},
        {"id": "st", "label": "Status", "classifier_kind": "enumeration", "literals": ["draft", "accepted"]},
        {"id": "nm", "label": "Named", "classifier_kind": "interface", "attributes": [_attr("n1", "name")]},
        {"id": "emp", "label": "Empty", "classifier_kind": "class"},
        {"id": "role", "label": "Role", "classifier_kind": "class", "association_class_of": "nary"},
    ],
    "package": [{"id": "core", "label": "Core"}, {"id": "arch", "label": "Archive"}],
    "association_node": [{"id": "nary"}],
}
_CONNECTIONS: list[dict[str, object]] = [
    {"id": "g1", "conn_type": "dt-generalization", "source": "dia", "target": "art"},
    {"id": "c1", "conn_type": "dt-composition", "source": "dia", "target": "fm", "src_multiplicity": "1",
     "tgt_multiplicity": "1"},
    {"id": "s1", "conn_type": "dt-association", "source": "art", "target": "st", "tgt_role": "status"},
    {"id": "r1", "conn_type": "dt-realization", "source": "art", "target": "nm"},
    {"id": "p1", "conn_type": "dt-package-member", "source": "art", "target": "core"},
    {"id": "p2", "conn_type": "dt-package-member", "source": "dia", "target": "core"},
    {"id": "e1", "conn_type": "dt-association-end", "source": "nary", "target": "art", "multiplicity": "*"},
    {"id": "e2", "conn_type": "dt-association-end", "source": "nary", "target": "dia", "multiplicity": "1"},
    {"id": "e3", "conn_type": "dt-association-end", "source": "nary", "target": "emp", "multiplicity": "0..1"},
]


def _drawn(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True, exist_ok=True)
    body = DatatypePumlRenderer({}).render_body(
        "Every kind", [], [], "datatype", tmp_path, diagram_entities=_ENTITIES, diagram_connections=_CONNECTIONS,
    )
    svg, warnings = render_puml_svg(body, tmp_path, "datatype")
    assert svg is not None, warnings
    return {"diagram_entities": {**_ENTITIES, "_connections": _CONNECTIONS}, "svg": svg}


def test_the_fixture_is_what_the_renderer_draws(tmp_path: Path) -> None:
    drawn = _drawn(tmp_path)
    if os.environ.get("DATATYPE_PICTURE_WRITE"):
        _FIXTURE.write_text(json.dumps(drawn, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    assert json.loads(_FIXTURE.read_text(encoding="utf-8")) == drawn, (
        "the fixture is stale: DATATYPE_PICTURE_WRITE=1 uv run pytest tests/rendering/test_datatype_picture_fixture.py"
    )


def test_each_classifier_and_the_empty_package_is_an_entity_and_the_holding_package_a_cluster(tmp_path: Path) -> None:
    svg = _drawn(tmp_path)["svg"]

    assert svg.count('class="entity"') == len(_ENTITIES["classifier"]) + 1
    assert svg.count('class="cluster"') == 1


def test_a_package_holding_nothing_yet_is_drawn(tmp_path: Path) -> None:
    """PlantUML leaves out an empty package block; a package just added on the canvas must still be drawn, or the
    canvas cannot read the picture at all. It is drawn as a folder of its own."""
    svg = _drawn(tmp_path)["svg"]

    assert 'data-qualified-name="_arch"' in svg
