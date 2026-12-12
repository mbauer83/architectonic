"""A record a diagram holds is named by the words its type draws on it.

Extraction named a held record by its `label`, `text` or `name` and otherwise by its id. An activity
decision carries none of the three: what is drawn in its diamond is its `condition`, and a switch's is its
`expression`. Every list that names a diagram's elements — the Reading panel's rows among them — showed
"d1" for the step the picture calls "Known?". Which field names a type's records is the type's to say
(`named_by` on the type it owns), and extraction asks it.
"""

from __future__ import annotations

from pathlib import Path

from src.application._diagram_entity_extraction import HeldRecordScope, extract_diagram_entities, held_record_scopes
from src.domain.ontology_representation.artifact_types import DiagramRecord
from src.infrastructure.app_bootstrap import get_module_registry


def _diagram(diagram_type: str, entities: dict[str, object]) -> DiagramRecord:
    return DiagramRecord(
        artifact_id="ACT@1700000000.NamedBy.a-flow", artifact_type="diagram", name="A flow", version="0.1.0",
        status="draft", diagram_type=diagram_type, path=Path("a-flow.puml"), extra={"diagram-entities": entities},
    )


def _names(diagram: DiagramRecord, scope: HeldRecordScope) -> dict[str, str]:
    return {record.display_alias or "": record.name for record in extract_diagram_entities(diagram, scope)}


def test_an_activity_decision_and_switch_are_named_by_what_is_asked_in_them() -> None:
    scope = held_record_scopes(get_module_registry().all_diagram_types().items())["activity"]
    diagram = _diagram("activity", {
        "action": [{"id": "a1", "label": "Ask"}],
        "decision": [{"id": "d1", "condition": "Known?"}, {"id": "d2"}],
        "switch": [{"id": "s1", "expression": "Which kind?"}],
    })

    assert _names(diagram, scope) == {"a1": "Ask", "d1": "Known?", "d2": "d2", "s1": "Which kind?"}


def test_a_type_that_says_nothing_names_its_records_as_before() -> None:
    scope = HeldRecordScope(keys=frozenset({"thing"}), named_by=(("other", "words"),))
    diagram = _diagram("anything", {"thing": [{"id": "t1", "words": "not asked", "text": "Told"}, {"id": "t2"}]})

    assert _names(diagram, scope) == {"t1": "Told", "t2": "t2"}
