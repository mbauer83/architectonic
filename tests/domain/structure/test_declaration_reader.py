"""The structure a type declares is read once, from its ontology, into facets.

Covers the reader's two jobs: the fields the ontology always carried become facets as they are
(`required_connections`, `cascade_delete_source`, `min`, the permitted table, required properties),
and the keys that complete them are read beside them. The served `required_connections` and the
enforced bounds come from the same reading, so they are tested as a pair through the fold that
writes an ontology entry into configuration form and the config parser that reads it back.
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from src.domain.diagrams.diagram_ontology_loader import diagram_ontology_from_mapping
from src.domain.diagrams.diagram_ontology_merge import ontology_fields_for_own_type
from src.domain.diagrams.diagram_type_config import diagram_type_ui_config_from_mapping
from src.domain.diagrams.structure._reading_connections import target_deletion_of
from src.domain.diagrams.structure.declaration import BandedFlow, Bridge, Cascade, Detach, Free, Ordinal
from src.domain.diagrams.structure.declaration_reader import required_connections_of
from src.domain.diagrams.structure.facets import (
    Condition,
    EndBound,
    KindCardinality,
    PermittedEnd,
    RequiredField,
)
from src.domain.modules.module_types import EntityTypeName

_ONTOLOGY = {
    "entity_types": {
        "lane": {"classes": ["band"], "min": 2, "on_delete": "refuse-while-holding"},
        "step": {
            "classes": ["flow"],
            "required_connections": [{"connection_type": "in-lane", "target": "lane", "cardinality": [1, 1]}],
            "connection_bounds": [
                {"connection": "next", "to": "@flow", "cardinality": [0, 1]},
                {"connection": "lost", "cardinality": [0, 0], "when": {"arrow": ["lost"]}},
            ],
            "properties": {"label": {"type": "string", "required": True}, "note": {"type": "string"}},
        },
    },
    "connection_types": {
        "in-lane": {"cascade_delete_source": True},
        "next": {"on_target_delete": {"bridge": "next"}},
    },
    "permitted_relationships": [["step", "lane", ["in-lane"]], ["@flow", "@flow", ["next"]]],
    "structure": {"arrangement": {"kind": "banded-flow", "band": "lane"}},
}


def test_a_type_without_a_structure_block_declares_none() -> None:
    ontology = diagram_ontology_from_mapping({k: v for k, v in _ONTOLOGY.items() if k != "structure"})

    assert ontology.structure.is_empty()


def test_the_fields_the_ontology_always_carried_become_facets() -> None:
    structure = diagram_ontology_from_mapping(_ONTOLOGY).structure

    bounds = {(b.kind, b.connection): b for b in structure.of_type(EndBound)}
    assert bounds["step", "in-lane"] == EndBound("step", "in-lane", "out", ("lane",), 1, 1)
    assert bounds["step", "next"].ends == ("step",)
    assert bounds["step", "lost"].when == Condition("arrow", frozenset({"lost"}))
    assert KindCardinality("lane", 2, None) in structure.facets
    assert RequiredField("step", ("label",)) in structure.facets
    assert {facet.connection: facet.pairs for facet in structure.of_type(PermittedEnd)} == {
        "in-lane": frozenset({("step", "lane")}), "next": frozenset({("step", "step")}),
    }
    assert structure.target_deletion("in-lane") == Cascade()
    assert structure.target_deletion("next") == Bridge("next")
    assert structure.node_deletion("lane") == "refuse-while-holding"
    assert structure.arrangement == BandedFlow("lane")


def test_an_older_boolean_reads_as_the_deletion_it_meant() -> None:
    assert target_deletion_of({"cascade_delete_source": True}) == Cascade()
    assert target_deletion_of({"cascade_delete_source": False}) == Detach()
    assert target_deletion_of({}) == Detach()


def test_the_three_types_declare_how_they_are_arranged() -> None:
    from src.diagram_types.activity import module as activity  # noqa: PLC0415
    from src.diagram_types.datatype import module as datatype  # noqa: PLC0415
    from src.diagram_types.sequence import module as sequence  # noqa: PLC0415

    assert activity.structure.arrangement == BandedFlow("swimlane")
    assert sequence.structure.arrangement == Ordinal({"x": "lifeline", "y": "message"})
    assert datatype.structure.arrangement == Free()


_cardinalities = st.tuples(st.integers(0, 3), st.one_of(st.none(), st.integers(0, 4)))


@given(st.lists(st.tuples(st.sampled_from(["required_connections", "connection_bounds"]), _cardinalities), max_size=4))
def test_the_served_required_connections_read_back_through_the_config_fold(
    stated: list[tuple[str, tuple[int, int | None]]],
) -> None:
    """Writer (`ontology_fields_for_own_type`) and reader (`required_connections_of`), as a pair."""
    entity: dict[str, object] = {"required_connections": [], "connection_bounds": []}
    for index, (key, (minimum, maximum)) in enumerate(stated):
        name = f"c{index}"
        entry = (
            {"connection_type": name, "target": "t", "cardinality": [minimum, maximum]}
            if key == "required_connections"
            else {"connection": name, "to": "t", "cardinality": [minimum, maximum]}
        )
        entity[key] = [*entity[key], entry]  # type: ignore[misc]
    ontology = diagram_ontology_from_mapping({"entity_types": {"k": entity}})
    folded = ontology_fields_for_own_type(ontology.entity_types[EntityTypeName("k")], ontology)

    config = diagram_type_ui_config_from_mapping(
        {"ui": {"diagram_only_types": [{"entity_type": "k", "label": "K", **folded}]}}, default_label="T",
    )

    assert config.diagram_only_types[0].required_connections == required_connections_of(entity)
    assert all(required.cardinality_min >= 1 for required in required_connections_of(entity))
