"""Unchecking a box switch writes the boxes drawn now down as the diagram's own, and the picture does not change
(B200 4.3, proposal tests 2 and 3).

Over every ArchiMate scene that computes its boxes, for each switch and both: the boxes are read off the picture
PlantUML draws (`box_write_down`), and the body drawn from what was written down, with the switch off, holds the
same boxes with the same members — compared by what each box holds, by the labels of the boxes round it, since a
written-down box is drawn under a grouping's alias where the computed one had a layer's or a type's. Re-checking
straight after gives every box back as it was computed; re-checking after an edit replaces exactly the own boxes
of that kind and keeps a box an author drew.
"""

from __future__ import annotations

import warnings
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from src.domain.artifact_id import stable_id
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.composition_box_switching import composition_switching
from src.infrastructure.rendering.diagram_builder import generate_puml_body
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rendering.layout.box_switching import BoxSwitching
from tests.rendering.test_automatic_boxes_written_down_as_ruled_groupings import _COMPUTED, _held, _two_flows
from tests.support.archimate_scenes import DIAGRAM_TYPE, Scene
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_OFF = {
    "layer": {"layer_boxes": "own"},
    "type": {"type_boxes": "own"},
    "both": {"layer_boxes": "own", "type_boxes": "own"},
}


@pytest.fixture(scope="module")
def repo_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("switches") / "engagements" / "ENG-SW" / "architecture-repository"
    for directory in ("model", "docs", "diagram-catalog/diagrams"):
        (root / directory).mkdir(parents=True)
    generate_static_includes(root)
    return root


def _identified(scene: Scene) -> Scene:
    """*scene* with every element under an id whose prefix is its type's own, as the model gives one: what a
    drawing is, the picture's join reads off its id. Aliases, and so the body, are the scene's."""
    prefix_of = {kind: prefix for prefix, kind in process_runtime_catalogs().ontology.entity_type_prefixes().items()}
    renamed = {
        entity.artifact_id: f"{prefix_of[entity.artifact_type]}@{entity.artifact_id.split('@', 1)[1]}"
        for entity in scene.entities
    }
    return replace(
        scene,
        entities=tuple(replace(entity, artifact_id=renamed[entity.artifact_id]) for entity in scene.entities),
        connections=tuple(
            replace(one, source=renamed[one.source], target=renamed[one.target],
                    artifact_id=f"{renamed[one.source]}---{renamed[one.target]}@@{one.conn_type}")
            for one in scene.connections
        ),
    )


_SCENES = [_identified(scene) for scene in (*_COMPUTED, _two_flows())]


def _drawn(scene: Scene, groupings: list[dict[str, object]] | None, options: Mapping[str, str]) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return generate_puml_body(
            scene.name, list(scene.entities), list(scene.connections), diagram_type=DIAGRAM_TYPE,
            authored_groupings=groupings or None, rendering_options=dict(options),
        )


def _switched(
    scene: Scene, root: Path, before: Mapping[str, str], after: Mapping[str, str],
    groupings: list[dict[str, object]],
) -> BoxSwitching:
    return composition_switching(
        DIAGRAM_TYPE, before, after, groupings,
        drawn=lambda stated, options: _drawn(scene, stated, options),
        statements=lambda stated: {
            "diagram-type": DIAGRAM_TYPE, "entity-ids-used": [entity.artifact_id for entity in scene.entities],
            "authored-groupings": stated,
        },
        repo_root=root, proposed=scene.entities,
    )


@pytest.mark.parametrize("off", sorted(_OFF))
@pytest.mark.parametrize("scene", _SCENES, ids=lambda scene: scene.slug)
def test_unchecking_writes_down_the_boxes_drawn_now_and_draws_the_same(scene: Scene, off: str, repo_root: Path) -> None:
    switching = _switched(scene, repo_root, {}, _OFF[off], [])

    assert _held(_drawn(scene, switching.groupings, _OFF[off]), scene) == _held(_drawn(scene, None, {}), scene)


@pytest.mark.parametrize("scene", _SCENES[:-1], ids=lambda scene: scene.slug)
def test_unchecking_then_rechecking_gives_every_box_back(scene: Scene, repo_root: Path) -> None:
    own = _switched(scene, repo_root, {}, _OFF["both"], [])
    back = _switched(scene, repo_root, _OFF["both"], {}, own.groupings)

    assert back.groupings == [] and len(back.replaced) == len(own.written_down)
    assert _drawn(scene, back.groupings, {}) == _drawn(scene, None, {})


def test_writing_down_again_adds_nothing(repo_root: Path) -> None:
    """A write that already states the boxes written down draws none of that kind over them: the fixed point an
    editor's preview followed by its save relies on."""
    scene = _SCENES[0]
    own = _switched(scene, repo_root, {}, _OFF["both"], [])

    again = _switched(scene, repo_root, {}, _OFF["both"], own.groupings)

    assert again.groupings == own.groupings and again.written_down == ()


def test_rechecking_after_an_edit_replaces_only_the_own_boxes_of_that_kind(repo_root: Path) -> None:
    scene = _SCENES[0]
    own = _switched(scene, repo_root, {}, _OFF["layer"], [])
    drew = {"label": "Picked by hand", "entity-ids": [stable_id(scene.entities[0].artifact_id)]}
    renamed = [{**own.groupings[0], "label": "Renamed"}, *own.groupings[1:], drew]

    back = _switched(scene, repo_root, _OFF["layer"], {}, renamed)

    assert back.groupings == [drew]
    assert {box.label for box in back.replaced} == {"Renamed", *(box.label for box in own.written_down[1:])}

