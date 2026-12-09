"""The diagram-type catalogue serves each type's declared structure — the read the canvas evaluates offers from.

The wire form is derived from the domain's values, so the test is the round trip: for every registered
type, what is served reads back into the declaration the write path enforces, facet for facet.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from src.domain.diagrams.structure.facets import EndBound
from src.infrastructure.app_bootstrap import build_module_registry
from src.infrastructure.rest.contracts.diagram_structure import (
    DiagramStructureResponse,
    structure_payload,
    tag_of,
)
from src.infrastructure.rest.routers.diagrams.types import router
from tests.support.api_app import build_api_app

_MODULES = build_module_registry(complete_vocabulary=True).all_diagram_types()


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(build_api_app(router)) as served:
        yield served


@pytest.mark.parametrize("name", sorted(str(name) for name in _MODULES))
def test_every_type_s_structure_is_served_whole_and_in_the_evaluator_s_order(name: str) -> None:
    module = next(module for key, module in _MODULES.items() if str(key) == name)
    declaration = module.structure

    payload = structure_payload(name, declaration, module.rendering_options)

    assert DiagramStructureResponse.model_validate(payload).model_dump(mode="json") == payload
    assert [facet["facet"] for facet in payload["facets"]] == [tag_of(type(f)) for f in declaration.facets]
    assert [option["name"] for option in payload["rendering_options"]] == [o.name for o in module.rendering_options]


def test_the_route_serves_a_declared_type_s_rules(client: TestClient) -> None:
    answer = client.get("/api/diagram-types/activity/structure")

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["arrangement"] == {"arrangement": "banded-flow", "band": "swimlane"}
    placement = [facet for facet in body["facets"] if facet["facet"] == tag_of(EndBound)
                 and facet["kind"] == "action" and facet["role"] == "placement"]
    assert placement and placement[0]["ends"] == ["swimlane"] and placement[0]["minimum"] == 1
    assert body["on_delete"]["swimlane"] == "refuse-while-holding"
    assert body["on_target_delete"]["step-flow"] == {"deletion": "bridge", "through": "step-flow"}


@pytest.mark.parametrize(("name", "offered"), [
    ("archimate-application", {
        "direction": "top_to_bottom", "type_markers": "icons", "layer_boxes": "automatic", "type_boxes": "automatic",
    }),
    ("c4-container", {"direction": "left_to_right", "node_descriptions": "hidden"}),
    ("activity", {}),
])
def test_the_route_serves_the_rendering_options_a_type_offers_with_their_defaults(
    client: TestClient, name: str, offered: dict[str, str],
) -> None:
    answer = client.get(f"/api/diagram-types/{name}/structure")

    assert answer.status_code == 200, answer.text
    options = answer.json()["rendering_options"]
    assert {option["name"]: option["default"] for option in options} == offered
    for option in options:
        assert option["default"] in [value["value"] for value in option["values"]] and option["label"]
        # A switch (B200) names its two values among the option's own.
        if option["switch"] is not None:
            assert {option["switch"]["on"], option["switch"]["off"]} == {value["value"] for value in option["values"]}


def test_an_unknown_type_is_not_found(client: TestClient) -> None:
    assert client.get("/api/diagram-types/no-such-type/structure").status_code == 404
