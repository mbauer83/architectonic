"""The skill evaluations kept in `tests/skills/evals/` name served skills and can be run.

Each file is one skill's evaluation set: trigger prompts (should load the skill) and near-miss prompts
(should not), and task prompts with the assertions a grader checks. They are run with skill-creator's
trigger runner and a with/without behaviour run; the files live here, outside the served directories, so
no deployment serves them.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.infrastructure.skills.catalog import SERVED_SKILLS, read_skills

EVALS = Path(__file__).resolve().parent / "evals"
FILES = sorted(EVALS.glob("*.json"))


def test_there_are_evaluations() -> None:
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_an_evaluation_names_a_served_skill_and_tests_both_ways(path: Path) -> None:
    evaluation = json.loads(path.read_text(encoding="utf-8"))
    served = {skill.name for skill in read_skills(SERVED_SKILLS)}

    assert evaluation["skill"] == path.stem and evaluation["skill"] in served
    triggers = evaluation["trigger"]
    assert all(isinstance(item["should_trigger"], bool) and item["query"].strip() for item in triggers)
    assert {item["should_trigger"] for item in triggers} == {True, False}, "positives and near-misses both"
    assert len({item["query"] for item in triggers}) == len(triggers)
    for task in evaluation["tasks"]:
        assert task["id"] and task["prompt"].strip() and task["assertions"]
