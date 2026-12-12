"""A diagram type says what reading a diagram of it offers, and REST and MCP answer the same.

The Reading panel offered one reach and one flow on every picture. On a sequence they followed where a
message is placed — a lifeline "reached" every message touching it, a message only its two lifelines — and
on an activity a step reached its lane. What there is to follow is the type's to say (`ReadingOffer`): a
reach in a sentence, whether its flow can be shown, and the connection kinds followed where they are only
some of what a diagram states. `GET /api/diagram-types` and `artifact_help` answer it for every type, and a
type that draws nothing to follow answers null.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.diagram_types._base import DiagramTypeBase
from src.diagram_types.activity._portable import ACTIVITY_PORTABLE_CONTENTS
from src.domain.diagrams.reading_offer import ALONG_DRAWN_RELATIONS, ReadingOffer, served_reading
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp.write.entity import artifact_help
from src.infrastructure.rest.routers.diagrams.types import router as types_router
from tests.support.api_app import build_api_app


def _over_rest() -> dict[str, object]:
    with TestClient(build_api_app(types_router)) as client:
        answer = client.get("/api/diagram-types")
    assert answer.status_code == 200, answer.text
    return {row["key"]: row["reading"] for row in answer.json()}


def _over_mcp() -> dict[str, object]:
    return {str(row["name"]): row["reading"] for row in artifact_help()["diagram_types"]}  # type: ignore[index, union-attr]


def _declared() -> dict[str, ReadingOffer | None]:
    kinds = process_runtime_catalogs().diagram_types.all_diagram_types()
    return {str(key): kind.reading for key, kind in kinds.items()}


def test_rest_and_mcp_answer_what_each_type_declares() -> None:
    declared = {key: served_reading(offer) for key, offer in _declared().items()}
    over_rest, over_mcp = _over_rest(), _over_mcp()

    assert over_rest, "the catalogue lists the types a diagram may be made of"
    assert all(over_rest[key] == declared[key] for key in over_rest)
    assert over_mcp == declared


def test_an_offer_is_served_as_its_reach_its_flow_and_what_it_follows() -> None:
    offer = ReadingOffer(reach="Along the pipes.", flow=False, follows=frozenset({"b-kind", "a-kind"}))

    assert served_reading(offer) == {"reach": "Along the pipes.", "flow": False, "follows": ["a-kind", "b-kind"]}
    drawn = ALONG_DRAWN_RELATIONS
    assert served_reading(drawn) == {"reach": drawn.reach, "flow": True, "follows": None}
    assert served_reading(None) is None


def test_a_view_of_the_model_is_read_along_the_relations_it_draws() -> None:
    assert _declared()["archimate-layered"] == ALONG_DRAWN_RELATIONS


def test_a_sequence_is_read_by_what_sets_off_what_and_shows_no_flow() -> None:
    offer = _declared()["sequence"]

    assert offer is not None and offer.flow is False and offer.follows is None
    assert "sends" in offer.reach and "receives" in offer.reach and "active" in offer.reach


def test_an_activity_is_read_along_the_flows_its_portable_file_carries_and_never_by_lane() -> None:
    offer = _declared()["activity"]

    assert offer is not None and offer.flow is False
    assert offer.follows == ACTIVITY_PORTABLE_CONTENTS.relation_types
    assert "step-flow" in offer.follows and "step-in-lane" not in offer.follows


def test_a_type_whose_body_is_a_table_offers_no_reading() -> None:
    class _Table(DiagramTypeBase):
        @property
        def body_is_a_table(self) -> bool:
            return True

    assert DiagramTypeBase.reading.fget(_Table.__new__(_Table)) is None  # type: ignore[attr-defined]
    tables = [key for key, kind in process_runtime_catalogs().diagram_types.all_diagram_types().items()
              if kind.body_is_a_table]
    assert all(_declared()[str(key)] is None for key in tables)
