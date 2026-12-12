"""What a diagram of a type can do is answered alike by `GET /api/diagram-types` and by help.

Help carried a type's `reading` and none of the other capabilities the type list serves — whether a diagram
of the type is arranged on the canvas, edited there, draws an element twice, hosts a candidate or leaves as
a portable file. An agent, which reads help and not the type list, learned each from a refusal. Both answers
are now the one statement (`served_capabilities`), so neither can say more than the other.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.infrastructure.mcp.artifact_mcp.write.entity import artifact_help
from src.infrastructure.rest.routers.diagrams.types import router as types_router
from tests.support.api_app import build_api_app

_OF_THE_ENTRY_ITSELF = {"key", "label", "description", "name", "accepted_domains"}


def _capabilities(row: dict[str, object]) -> dict[str, object]:
    return {field: value for field, value in row.items() if field not in _OF_THE_ENTRY_ITSELF}


def test_help_states_every_capability_the_type_list_states_and_the_same_value() -> None:
    with TestClient(build_api_app(types_router)) as client:
        answer = client.get("/api/diagram-types")
    assert answer.status_code == 200, answer.text
    listed = {row["key"]: _capabilities(row) for row in answer.json()}
    helped = {str(row["name"]): _capabilities(row) for row in artifact_help()["diagram_types"]}  # type: ignore[index, union-attr, arg-type]

    assert listed, "the catalogue lists the types a diagram may be made of"
    assert all(len(capabilities) > 1 for capabilities in listed.values()), "more is served than the reading"
    assert {key: helped[key] for key in listed} == listed
