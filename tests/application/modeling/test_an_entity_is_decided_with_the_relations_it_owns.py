"""An entity's unit of decision in a review includes the relations it owns. [B228 item 7]

Accepting an owner while one of its open relations is left out would leave that relation stated nowhere once
the rest is rejected. So the selection is refused naming the relation (`relation_split`), unless the relation
is accepted too or dropped explicitly; including what is needed takes the owned relations along.
"""

from __future__ import annotations

from src.application.modeling.review_graph import ReviewGraph
from src.application.modeling.review_units import ChangeKey, ReviewUnit, Standing

OWNER = ChangeKey("entity", "REQ@1.A.owner")
OTHER_END = ChangeKey("entity", "REQ@2.B.other-end")
OWNED = ChangeKey("relation", "REQ@1.A---REQ@2.B@@archimate-aggregation")
UNRELATED = ChangeKey("entity", "REQ@3.C.unrelated")


def _unit(key: ChangeKey, *needs: ChangeKey, standing: Standing = "open") -> ReviewUnit:
    return ReviewUnit(
        key=key, name=key.artifact_id, status="added", standing=standing, digest="d", fields=(),
        needs=frozenset(needs), paths=(),
    )


def _graph(other_end: Standing = "open") -> ReviewGraph:
    return ReviewGraph([
        _unit(OWNER), _unit(OTHER_END, standing=other_end), _unit(OWNED, OWNER, OTHER_END), _unit(UNRELATED),
    ])


def test_the_relations_an_entity_owns_are_read_from_their_ids() -> None:
    assert _graph().owned_relations(OWNER) == {OWNED}
    assert _graph().owned_relations(OTHER_END) == frozenset()


def test_accepting_an_owner_without_its_open_relation_is_refused_naming_the_relation() -> None:
    refusal = _graph().refusal([OWNER])

    assert refusal is not None and refusal.code == "relation_split"
    assert set(refusal.concerns) == {OWNED}
    assert "accept it too, drop it explicitly, or leave both for the rejection" in refusal.concerns[OWNED]


def test_where_the_other_end_is_rejected_the_refusal_says_the_relation_cannot_be_accepted() -> None:
    refusal = _graph(other_end="rejected").refusal([OWNER])

    assert refusal is not None and refusal.code == "relation_split"
    assert "cannot be accepted: drop it explicitly, or leave both for the rejection" in refusal.concerns[OWNED]


def test_accepting_both_ends_and_the_relation_is_consistent() -> None:
    assert _graph().refusal([OWNER, OWNED, OTHER_END]) is None


def test_the_owner_is_accepted_with_the_relation_dropped_explicitly() -> None:
    assert _graph().refusal([OWNER], dropped=[OWNED]) is None
    assert _graph(other_end="rejected").refusal([OWNER], dropped=[OWNED]) is None


def test_only_a_relation_a_chosen_owner_owns_can_be_dropped() -> None:
    refusal = _graph().refusal([UNRELATED], dropped=[OWNED])

    assert refusal is not None and refusal.code == "not_droppable"
    assert set(refusal.concerns) == {OWNED}


def test_including_what_is_needed_takes_the_owned_relations_and_their_other_ends() -> None:
    assert _graph().with_owned_relations([OWNER]) == {OWNER, OWNED, OTHER_END}
    assert _graph().with_owned_relations([OWNER], dropped=[OWNED]) == {OWNER}


def test_a_relation_that_cannot_be_accepted_is_not_taken_along_and_the_split_is_named() -> None:
    graph = _graph(other_end="rejected")

    selection = graph.with_owned_relations([OWNER])

    assert selection == {OWNER}
    refusal = graph.refusal(selection)
    assert refusal is not None and refusal.code == "relation_split"


def test_an_entity_that_owns_nothing_open_is_accepted_alone() -> None:
    assert _graph().refusal([OTHER_END]) is None
    assert _graph().refusal([UNRELATED]) is None
