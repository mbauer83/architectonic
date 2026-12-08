"""What makes a selection of a review's changes consistent, over the needs between them. [B162]

A selection is consistent when everything its members need is in it or already on `main`, nothing in it needs a
change that can no longer be accepted, and every member is open. A change that cannot be accepted blocks
everything that needs it, with the reason naming it.
"""

from __future__ import annotations

from src.application.modeling.review_graph import ReviewGraph
from src.application.modeling.review_units import ChangeKey, ReviewUnit, Standing, standing_of

ENTITY = ChangeKey("entity", "REQ@1.A.a")
RELATION = ChangeKey("relation", "REQ@1.A---REQ@2.B@@archimate-association")
DIAGRAM = ChangeKey("diagram", "DIA@3.C.c")
ON_MAIN = ChangeKey("entity", "REQ@4.D.d")


def _unit(key: ChangeKey, *needs: ChangeKey, standing: Standing = "open") -> ReviewUnit:
    return ReviewUnit(
        key=key, name=key.artifact_id, status="added", standing=standing, digest="d", fields=(),
        needs=frozenset(needs), paths=(),
    )


def test_choosing_a_change_includes_what_it_needs_transitively() -> None:
    graph = ReviewGraph([_unit(ENTITY), _unit(RELATION, ENTITY), _unit(DIAGRAM, RELATION)])

    assert graph.closure([DIAGRAM]) == {DIAGRAM, RELATION, ENTITY}
    assert graph.needed_by(ENTITY) == {RELATION}


def test_a_selection_missing_a_need_is_refused_naming_it() -> None:
    graph = ReviewGraph([_unit(ENTITY), _unit(RELATION, ENTITY)])

    refusal = graph.refusal([RELATION])

    assert refusal is not None and refusal.code == "needs_missing"
    assert set(refusal.concerns) == {ENTITY}
    assert graph.refusal([RELATION, ENTITY]) is None


def test_a_need_already_on_main_is_met() -> None:
    graph = ReviewGraph([_unit(ON_MAIN, standing="upstream"), _unit(RELATION, ON_MAIN)])

    assert graph.refusal([RELATION]) is None
    assert graph.closure([RELATION]) == {RELATION}


def test_a_change_that_needs_a_rejected_one_is_blocked_with_its_name() -> None:
    graph = ReviewGraph([_unit(ENTITY, standing="rejected"), _unit(RELATION, ENTITY), _unit(DIAGRAM, RELATION)])

    assert graph.blocked_by(DIAGRAM) == f"needs {RELATION.artifact_id}, which cannot be accepted"
    refusal = graph.refusal([DIAGRAM, RELATION])
    assert refusal is not None and refusal.code == "needs_rejected"


def test_only_open_changes_can_be_chosen() -> None:
    graph = ReviewGraph([_unit(ENTITY, standing="moved_upstream")])

    refusal = graph.refusal([ENTITY])

    assert refusal is not None and refusal.code == "not_open"
    assert graph.open_keys() == (ENTITY,), "a change main moved is still left to decide: rejecting is its decision"


def test_changes_that_need_each_other_move_together() -> None:
    one, two = ChangeKey("document", "STD@1.X.x"), ChangeKey("document", "STD@2.Y.y")
    graph = ReviewGraph([_unit(one, two), _unit(two, one), _unit(ENTITY)])

    assert graph.moves_with(one) == {two}
    assert graph.moves_with(ENTITY) == frozenset()


def test_standing_follows_the_decision_then_the_content() -> None:
    assert standing_of(base="a", proposed="b", upstream="a", decided=None) == "open"
    assert standing_of(base="a", proposed="b", upstream="b", decided=None) == "upstream"
    assert standing_of(base="a", proposed="b", upstream="c", decided=None) == "moved_upstream"
    assert standing_of(base="a", proposed="b", upstream="c", decided="reject") == "rejected"
    assert standing_of(base=None, proposed="b", upstream="b", decided="accept") == "accepted"
