"""The skills reference table, generated from each skill's own frontmatter.

A skill's `name` and `description` are what an agent's host reads to decide whether to load it, so the
published table states exactly those, from the same file, and cannot describe a skill other than the
one an agent is offered.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.domain.markdown_table import escape_cell, format_table
from src.domain.repository.frontmatter import parse_frontmatter


@dataclass(frozen=True)
class SkillInfo:
    name: str
    description: str
    files: int


def collect_skills(skills_root: Path) -> list[SkillInfo]:
    """Every skill under `skills_root`, by name: one directory holding a `SKILL.md`."""
    skills = []
    for skill_file in sorted(skills_root.glob("*/SKILL.md")):
        frontmatter = parse_frontmatter(skill_file.read_text(encoding="utf-8"))
        name, description = frontmatter.get("name"), frontmatter.get("description")
        if not isinstance(name, str) or not isinstance(description, str):
            raise ValueError(f"{skill_file} needs a name and a description in its frontmatter")
        if name != skill_file.parent.name:
            raise ValueError(f"{skill_file} is named {name!r}, but its directory is {skill_file.parent.name!r}")
        files = sum(1 for path in skill_file.parent.rglob("*") if path.is_file() and "__pycache__" not in path.parts)
        skills.append(SkillInfo(name=name, description=" ".join(description.split()), files=files))
    return skills


def render_skills_table(skills: list[SkillInfo]) -> str:
    return format_table(
        ("Skill", "Files", "When an agent loads it"),
        [(f"`{skill.name}`", str(skill.files), escape_cell(skill.description)) for skill in skills],
    )
