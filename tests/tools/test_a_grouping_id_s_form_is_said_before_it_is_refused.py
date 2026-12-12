"""The form of a grouping's id is stated where groupings are described, in the words of its refusal.

`g-implementation` was refused as an id, and the limit — 'g-' and 4 to 12 letters or digits — was stated only
by that refusal. The rule has one owner (`authored_groupings`); the two tools that take groupings describe
them once together, and that description says the owner's words.
"""

from __future__ import annotations

from src.domain.diagrams.authored_groupings import GROUPING_ID_FORM, check_groupings
from src.infrastructure.mcp.artifact_mcp.edit_tool_descriptions import GROUPING_RULES_AND_IDS


def test_the_description_of_groupings_states_the_form_of_an_id() -> None:
    assert GROUPING_ID_FORM in GROUPING_RULES_AND_IDS


def test_the_refusal_of_an_id_states_the_same_form() -> None:
    problems = check_groupings([{"id": "g-implementation", "label": "Implementation", "entity-ids": []}])

    assert any(GROUPING_ID_FORM in problem and "g-implementation" in problem for problem in problems)
