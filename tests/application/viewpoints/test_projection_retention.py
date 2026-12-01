"""What a viewpoint answer carries of its population: the retention rule, and the per-connection chain read.

The execution and its styled projection read one rule (`projection_retention`): at most `limit`
entities, primary before expanded, and of the connections between them at most `connection_limit`,
modelled before derived, each in id order. A derived connection's ordered witness chain is not in the
rows; it is read for one connection (`ordered_witness_chain`).

The regression these stand for: on this repository's own model `goal-realization` kept 227 entities
under a limit of 500 and answered 3,284 derived connections with their chains — 6.3 MB — and its
projection answered the whole population, 6.9 MB.
"""

from __future__ import annotations

from src.application.viewpoints.projection_retention import (
    retained_connection_ids,
    retained_entity_ids,
    retained_projection,
)
from src.application.viewpoints.result_summaries import ordered_witness_chain
from src.domain.viewpoints.viewpoint_projection import ProjectedOccurrence, ViewpointProjection
from tests.application.viewpoints._fixtures import Store, connection


def _entity(item_id: str, membership: str = "primary") -> ProjectedOccurrence:
    return ProjectedOccurrence(item_id=item_id, item_kind="entity", state="visible", membership=membership)  # type: ignore[arg-type]


def _connection(item_id: str, source: str, target: str, *, derived: bool = False) -> ProjectedOccurrence:
    return ProjectedOccurrence(
        item_id=item_id, item_kind="connection", state="visible", source_id=source, target_id=target,
        certainty="certain" if derived else None, via_connection_ids=("CON@x",) if derived else (),
    )


#: Three primary entities and one expanded, fully connected by one modelled and one derived edge each way.
_PROJECTION = ViewpointProjection(
    target="repository",
    items=(
        _entity("E@c"), _entity("E@a"), _entity("E@b"), _entity("E@ctx", "expanded"),
        _connection("C@ab", "E@a", "E@b"), _connection("C@bc", "E@b", "E@c"),
        _connection("D@ab", "E@a", "E@b", derived=True), _connection("D@ac", "E@a", "E@c", derived=True),
        _connection("C@actx", "E@a", "E@ctx"),
    ),
)


class TestEntities:
    def test_primary_members_are_kept_before_expanded_context(self) -> None:
        assert retained_entity_ids(_PROJECTION, 3) == {"E@a", "E@b", "E@c"}
        assert retained_entity_ids(_PROJECTION, 4) == {"E@a", "E@b", "E@c", "E@ctx"}


class TestConnections:
    def test_only_connections_between_kept_entities_modelled_before_derived(self) -> None:
        kept = retained_entity_ids(_PROJECTION, 3)

        assert retained_connection_ids(_PROJECTION, kept, 2, Store()) == {"C@ab", "C@bc"}
        assert retained_connection_ids(_PROJECTION, kept, 3, Store()) == {"C@ab", "C@bc", "D@ab"}
        assert retained_connection_ids(_PROJECTION, kept, 99, Store()) == {"C@ab", "C@bc", "D@ab", "D@ac"}


class TestTheRetainedProjection:
    def test_it_answers_what_the_limits_keep_and_says_how_much_more_there_was(self) -> None:
        retained = retained_projection(_PROJECTION, 3, 2, Store())

        assert {item.item_id for item in retained.projection.items} == {"E@a", "E@b", "E@c", "C@ab", "C@bc"}
        assert (retained.total_entity_count, retained.returned_entity_count) == (4, 3)
        assert (retained.total_connection_count, retained.returned_connection_count) == (5, 2)
        assert retained.truncated
        assert (retained.entity_limit, retained.connection_limit) == (3, 2)

    def test_nothing_cut_is_not_truncated(self) -> None:
        assert not retained_projection(_PROJECTION, 4, 99, Store()).truncated


class TestAWitnessChainReadForOneConnection:
    def test_it_is_ordered_from_source_to_target(self) -> None:
        store = Store(connections=[
            connection(artifact_id="CON@bc", source="ENT@B", target="ENT@C"),
            connection(artifact_id="CON@ab", source="ENT@A", target="ENT@B"),
        ])

        steps = ordered_witness_chain("ENT@A", "ENT@C", ["CON@bc", "CON@ab"], store)

        assert [step.connection_id for step in steps] == ["CON@ab", "CON@bc"]

    def test_a_deleted_witness_makes_the_chain_unavailable(self) -> None:
        store = Store(connections=[connection(artifact_id="CON@ab", source="ENT@A", target="ENT@B")])

        assert ordered_witness_chain("ENT@A", "ENT@C", ["CON@ab", "CON@gone"], store) == ()
