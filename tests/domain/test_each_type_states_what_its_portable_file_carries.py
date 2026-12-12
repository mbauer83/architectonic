"""XC1, XC9, XC11 per type: a type whose `diagram-entities` hold more than its picture draws states what it draws.

The statement is the type's, made beside its renderer; these hold that every type the allow-list says must
state one does, that it names only the type's own kinds and connection types, and that what it lets leave is
what the picture draws — a message the renderer keeps only as a comment, and the fields a card does not draw,
do not leave.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from src.domain.diagrams.portable_contents import CONNECTIONS_KEY, PortableContents
from src.domain.diagrams.portable_reading import STATED_PORTABLE_TYPES
from src.domain.modules.module_types import DiagramTypeName
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.infrastructure.app_bootstrap import build_module_registry


@pytest.fixture(scope="module")
def modules() -> Mapping[str, DiagramTypeModule]:
    registry = build_module_registry(complete_vocabulary=True)
    return {name: registry.all_diagram_types()[DiagramTypeName(name)] for name in STATED_PORTABLE_TYPES}


def _statement(modules: Mapping[str, DiagramTypeModule], name: str) -> PortableContents:
    statement = modules[name].portable_contents
    assert statement is not None, f"{name} must state what its picture draws"
    return statement


@pytest.mark.parametrize("name", sorted(STATED_PORTABLE_TYPES))
def test_each_stated_type_names_only_its_own_kinds_and_connection_types(
    modules: Mapping[str, DiagramTypeModule], name: str,
) -> None:
    module, statement = modules[name], _statement(modules, name)
    own_connections = {str(conn) for conn in module.own_connection_types}

    assert set(statement.elements) <= set(module.held_record_keys)
    assert statement.relation_types <= own_connections
    assert {end for arrow in statement.arrows for end in (arrow.sender, arrow.receiver)} <= own_connections
    assert {arrow.kind for arrow in statement.arrows} <= set(statement.elements)


def _links(*links: tuple[str, str, str]) -> list[dict[str, str]]:
    return [{"id": f"c{i}", "conn_type": kind, "source": source, "target": target}
            for i, (kind, source, target) in enumerate(links)]


def test_a_message_the_renderer_keeps_only_as_a_comment_does_not_leave(
    modules: Mapping[str, DiagramTypeModule],
) -> None:
    statement = _statement(modules, "sequence")
    entities: dict[str, object] = {
        "lifeline": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
        "message": [
            {"id": "m1", "label": "drawn"},
            {"id": "m2", "label": "kept as a comment", "arrow": "sync"},
            {"id": "m3", "label": "lost on its way", "arrow": "lost"},
            {"id": "m4", "label": "back", "arrow": "return"},
        ],
        CONNECTIONS_KEY: _links(("seq-from", "m1", "a"), ("seq-to", "m1", "b"), ("seq-from", "m2", "a"),
                                ("seq-from", "m3", "b")),
    }

    assert set(statement.drawn_items(entities)) == {"a", "b", "m1", "m3", "m4"}
    assert statement.arrow_ends(entities) == [("message", "m1", "a", "b")]
    carried = statement.carried(entities)
    assert carried["message"] == [{"id": "m1"}, {"arrow": "lost", "id": "m3"}, {"arrow": "return", "id": "m4"}]
    assert "m2" not in str(carried) and "label" not in str(carried)


def test_a_sequence_file_carries_what_the_pages_reading_follows(modules: Mapping[str, DiagramTypeModule]) -> None:
    """The page reads a sequence by its placements (`seq-from`, `seq-to`) and by which message closes its sender's
    activation (`arrow`, `deactivate_source`): the file carries both, so its reader reads it as the page does."""
    statement = _statement(modules, "sequence")
    entities: dict[str, object] = {
        "lifeline": [{"id": "a"}, {"id": "b"}],
        "message": [{"id": "m1", "label": "go", "deactivate_source": True}],
        CONNECTIONS_KEY: _links(("seq-from", "m1", "a"), ("seq-to", "m1", "b")),
    }

    assert {"seq-from", "seq-to"} <= statement.relation_types
    assert statement.carried(entities)["message"] == [{"deactivate_source": True, "id": "m1"}]


def test_a_card_leaves_with_what_it_draws_and_nothing_it_does_not(modules: Mapping[str, DiagramTypeModule]) -> None:
    statement = _statement(modules, "datatype")
    card = {"id": "CLF@1.x.order", "label": "Order", "classifier_kind": "class", "role": "not drawn",
            "provenance": "not drawn", "attributes": [{"id": "a1", "name": "n", "note": "not drawn"}]}

    assert statement.carried({"classifier": [card]}) == {"classifier": [{"id": "CLF@1.x.order"}]}
    assert statement.elements["classifier"].shown == {"classifier_kind", "is_abstract"}


def test_an_activitys_lanes_membership_and_notes_are_not_relations(modules: Mapping[str, DiagramTypeModule]) -> None:
    statement = _statement(modules, "activity")

    assert {"step-flow", "step-then", "step-else"} <= statement.relation_types
    assert not {"step-in-lane", "step-note-of", "step-contains", "region-contains"} & statement.relation_types
    assert "note" not in statement.elements
