"""A composition (a preview, a canvas session's picture, a create) is drawn from the model its type prepares.

A data-type attribute's type is stored as `{kind: primitive, name: String}` or `{kind: classifier, id: …}`, and the
type's `prepare_render_model` turns it into the words PlantUML draws. The write's own render path asked for it; the
composition path (`generate_puml_body`, which every preview and the canvas's `parts/preview` take) did not, so the
canvas drew `name : {'kind': 'primitive', 'name': 'String'}` where the saved diagram reads `name : String`.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.rendering.diagram_builder import generate_puml_body
from src.infrastructure.write.artifact_write.diagram_render import _render_diagram_entities_puml

_ENTITIES: dict[str, object] = {"classifier": [
    {"id": "a", "label": "Artifact", "classifier_kind": "class", "attributes": [
        {"id": "a1", "name": "name", "type": {"kind": "primitive", "name": "String"}},
        {"id": "a2", "name": "kind", "type": {"kind": "classifier", "id": "k"}}]},
    {"id": "k", "label": "Kind", "classifier_kind": "enumeration", "literals": ["x"]},
]}


def test_a_composition_draws_an_attribute_type_by_its_words(tmp_path: Path) -> None:
    puml = generate_puml_body("Model", [], [], diagram_type="datatype", repo_root=tmp_path, diagram_entities=_ENTITIES)

    assert "+ name : String" in puml
    assert "+ kind : Kind" in puml
    assert "{'kind'" not in puml


def test_the_composition_and_the_write_draw_the_same_body(tmp_path: Path) -> None:
    composed = generate_puml_body("Model", [], [], diagram_type="datatype", repo_root=tmp_path,
                                  diagram_entities=_ENTITIES)

    assert composed == _render_diagram_entities_puml("datatype", "Model", dict(_ENTITIES), None, tmp_path)
