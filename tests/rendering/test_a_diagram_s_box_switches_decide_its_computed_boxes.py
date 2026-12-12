"""A diagram's two box switches decide which boxes its body computes, and nothing else does (B200, 4.1).

`layer_boxes` defaults to `automatic` and `type_boxes` to `own`: a new diagram draws no type box until its author
switches them on, and a diagram drawn with them before states so after the repository upgrade.
Stated `own`, no box of that kind is computed — whether or not the diagram states a grouping, so deleting
its last own box brings no computed one back (finding F2).
"""

from __future__ import annotations

import re
import warnings

import pytest

from src.domain.diagrams.layout.box_aliases import BoxKind, box_kind
from src.infrastructure.rendering.diagram_builder import generate_puml_body
from tests.support.archimate_scenes import DIAGRAM_TYPE, SCENES, Scene

#: Scenes that state no grouping: every box they draw is computed.
_UNSTATED = [scene for scene in SCENES if not scene.statements.get("authored_groupings")]


def _body(scene: Scene, options: dict[str, str] | None) -> str:
    statements = {**scene.statements, **({"rendering_options": options} if options is not None else {})}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return generate_puml_body(
            scene.name, list(scene.entities), list(scene.connections), diagram_type=DIAGRAM_TYPE,
            **statements,  # type: ignore[arg-type]
        )


def _computed(body: str, kind: BoxKind) -> list[str]:
    return [alias for alias in re.findall(r" as (\w+) \{", body) if box_kind(alias, element_aliases=()) is kind]


#: Both kinds of box computed: what every diagram drew before type boxes became the author's choice.
_BOTH = {"layer_boxes": "automatic", "type_boxes": "automatic"}


@pytest.mark.parametrize("scene", SCENES, ids=lambda scene: scene.slug)
def test_no_statement_draws_layer_boxes_and_no_type_box(scene: Scene) -> None:
    assert _body(scene, {"layer_boxes": "automatic", "type_boxes": "own"}) == _body(scene, None)


def test_the_scenes_compute_both_kinds_of_box_when_both_are_switched_on() -> None:
    """The cases below would prove nothing over scenes that compute no box."""
    bodies = [_body(scene, _BOTH) for scene in _UNSTATED]
    assert any(_computed(body, BoxKind.DOMAIN) for body in bodies)
    assert any(_computed(body, BoxKind.TYPE) for body in bodies)


@pytest.mark.parametrize("scene", _UNSTATED, ids=lambda scene: scene.slug)
def test_layer_boxes_own_compute_no_layer_box_and_keep_the_type_boxes(scene: Scene) -> None:
    automatic, own = _body(scene, _BOTH), _body(scene, {**_BOTH, "layer_boxes": "own"})

    assert _computed(own, BoxKind.DOMAIN) == []
    assert len(_computed(own, BoxKind.TYPE)) == len(_computed(automatic, BoxKind.TYPE))


@pytest.mark.parametrize("scene", _UNSTATED, ids=lambda scene: scene.slug)
def test_type_boxes_own_compute_no_type_box_and_keep_the_layer_boxes(scene: Scene) -> None:
    automatic, own = _body(scene, _BOTH), _body(scene, {**_BOTH, "type_boxes": "own"})

    assert _computed(own, BoxKind.TYPE) == []
    assert _computed(own, BoxKind.DOMAIN) == _computed(automatic, BoxKind.DOMAIN)


@pytest.mark.parametrize("scene", _UNSTATED, ids=lambda scene: scene.slug)
def test_a_diagram_whose_boxes_are_its_own_and_that_states_none_computes_none(scene: Scene) -> None:
    """F2: the last own box deleted leaves no box, rather than bringing every computed one back."""
    body = _body(scene, {"layer_boxes": "own", "type_boxes": "own"})

    assert _computed(body, BoxKind.DOMAIN) == [] and _computed(body, BoxKind.TYPE) == []
    for drawn in scene.entities:
        assert f" as {drawn.display_alias}" in body, "what no box holds is still drawn"
