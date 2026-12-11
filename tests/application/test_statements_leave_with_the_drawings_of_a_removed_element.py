"""What `diagram-entities` states of an element's drawings is read off it by the one reader of occurrences."""

from __future__ import annotations

from src.application.diagram_occurrences import statements_without_the_drawings_of

ARCHIVE = "APP@1700000001.aaaaaa.archive"
LEDGER = "APP@1700000002.bbbbbb.ledger"


def _statements() -> dict[str, object]:
    return {
        "occurrence": [{"id": "archive-again", "backing_entity_id": ARCHIVE},
                       {"id": "box", "backing_entity_id": LEDGER, "visual_role": "replica"}],
        "display_labels": {"APP@1700000001.aaaaaa": "Cold store", "archive-again": "Cold copy", LEDGER: "Hot"},
        "display_icons": {ARCHIVE: "local:box", "box": {"icon": "local:box", "style": "badge"}},
        "type_icons": {"application-component": "local:box"},
        "icons": {"box": {"name": "Box"}, "archive-again": {"name": "Named as a drawing is"}},
    }


def test_the_drawings_of_a_removed_element_and_what_is_stated_of_them_go() -> None:
    kept, went = statements_without_the_drawings_of(_statements(), [ARCHIVE])

    assert went == ["archive-again"]
    assert kept["occurrence"] == [{"id": "box", "backing_entity_id": LEDGER, "visual_role": "replica"}]
    assert kept["display_labels"] == {LEDGER: "Hot"}, "a key spelled short names the element too"
    assert kept["display_icons"] == {"box": {"icon": "local:box", "style": "badge"}}


def test_statements_keyed_by_something_else_are_not_read_as_instances() -> None:
    """A diagram's own icon may be keyed as a drawing is named; it is an icon, and the write decides its use."""
    before = _statements()

    kept, _went = statements_without_the_drawings_of(before, [ARCHIVE])

    assert kept["icons"] == before["icons"]
    assert kept["type_icons"] == before["type_icons"]


def test_a_key_left_stating_nothing_is_left_out_and_an_empty_one_is_kept() -> None:
    statements: dict[str, object] = {
        "occurrence": [{"id": "archive-again", "backing_entity_id": ARCHIVE}],
        "display_labels": {ARCHIVE: "Cold store"}, "display_icons": {},
    }

    kept, went = statements_without_the_drawings_of(statements, ["APP@1700000001.aaaaaa"])

    assert went == ["archive-again"]
    assert kept == {"display_icons": {}}


def test_nothing_removed_leaves_the_statements_as_they_are() -> None:
    assert statements_without_the_drawings_of(_statements(), []) == (_statements(), [])


def test_what_is_stated_of_an_entity_not_held_is_named_by_the_key_that_states_it() -> None:
    from src.application.diagram_occurrences import stated_of_entities_not_held  # noqa: PLC0415

    statements = _statements()

    stated = stated_of_entities_not_held(statements, [LEDGER])

    kept, went = statements_without_the_drawings_of(statements, [ARCHIVE])
    assert stated["occurrence"] == went
    assert all(instance not in (kept.get(key) or {}) for key, instances in stated.items() if key != "occurrence"
               for instance in instances)
    assert stated_of_entities_not_held(statements, [LEDGER, ARCHIVE]) == {}
