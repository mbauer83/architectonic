"""The skills reference table, generated from each skill's own frontmatter.

A skill's `name` and `description` are what an agent's host reads to decide whether to load it, so the
published table states exactly those, from the same file, and cannot describe a skill other than the
one an agent is offered.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.domain.markdown_table import escape_cell, format_table
from src.infrastructure.skills.catalog import read_skills


@dataclass(frozen=True)
class SkillInfo:
    name: str
    description: str
    files: int


def collect_skills(skills_root: Path) -> list[SkillInfo]:
    """Every skill under `skills_root`, by name: one directory holding a `SKILL.md`."""
    return [
        SkillInfo(name=skill.name, description=" ".join(skill.description.split()), files=len(skill.files))
        for skill in read_skills(skills_root)
    ]


def render_skills_table(skills: list[SkillInfo]) -> str:
    return format_table(
        ("Skill", "Files", "When an agent loads it"),
        [(f"`{skill.name}`", str(skill.files), escape_cell(skill.description)) for skill in skills],
    )
