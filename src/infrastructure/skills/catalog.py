"""Where the skills live, and what one skill is: its frontmatter and its files.

Two directories hold skills. `skills/` holds the product skills: they teach an agent to use a deployment, and they are
what the skills reference documents and what the MCP mounts serve. `skills-contrib/` holds the contributor skills:
they name paths of a source checkout, which a deployment's user does not have, so nothing serves them.

A skill is a directory holding a `SKILL.md` whose frontmatter names it after the directory and describes it. Its
frontmatter is read by the one reader of that fence (`src.domain.repository.frontmatter`), and every file of the skill
is listed with its bytes, so the reference, the served listing and the digests a client checks all come from the same
reading.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.deployment.layout import source_tree_root

SKILL_FILE = "SKILL.md"
SERVED_SKILLS = source_tree_root() / "skills"
CONTRIBUTOR_SKILLS = source_tree_root() / "skills-contrib"


@dataclass(frozen=True)
class SkillFile:
    """One file of a skill: its path inside the skill directory, and its bytes."""

    path: str
    content: bytes

    @property
    def digest(self) -> str:
        return f"sha256:{hashlib.sha256(self.content).hexdigest()}"


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    frontmatter: dict[str, object]
    files: tuple[SkillFile, ...]

    def file(self, path: str) -> SkillFile | None:
        return next((entry for entry in self.files if entry.path == path), None)


def _files(directory: Path) -> tuple[SkillFile, ...]:
    paths = sorted(
        path for path in directory.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )
    return tuple(SkillFile(path.relative_to(directory).as_posix(), path.read_bytes()) for path in paths)


def read_skill(directory: Path) -> Skill:
    """The skill in `directory`, refused when its frontmatter does not name and describe it."""
    skill_file = directory / SKILL_FILE
    frontmatter = parse_frontmatter(skill_file.read_text(encoding="utf-8"))
    name, description = frontmatter.get("name"), frontmatter.get("description")
    if not isinstance(name, str) or not isinstance(description, str):
        raise ValueError(f"{skill_file} needs a name and a description in its frontmatter")
    if name != directory.name:
        raise ValueError(f"{skill_file} is named {name!r}, but its directory is {directory.name!r}")
    return Skill(name=name, description=description, frontmatter=dict(frontmatter), files=_files(directory))


def read_skills(root: Path) -> list[Skill]:
    """Every skill under `root`, by name; none when the directory is absent."""
    return [read_skill(skill_file.parent) for skill_file in sorted(root.glob(f"*/{SKILL_FILE}"))]


#: Files several skills bundle, kept once here. A skill whose `SKILL.md` names `references/<file>` holds a copy
#: of it, written by generator 5 (`tools/docs/generate_mcp_docs.py`): a skill is installed and served as one
#: self-contained directory, so it cannot point outside itself, and a copy written from one source cannot drift.
SHARED_DIRECTORY = "_shared"


def shared_reference_copies(root: Path) -> dict[Path, bytes]:
    """Every copy of a shared file the skills under `root` must hold, by its path, with the bytes it must hold."""
    shared = root / SHARED_DIRECTORY
    sources = {path.name: path.read_bytes() for path in sorted(shared.glob("*")) if path.is_file()}
    copies: dict[Path, bytes] = {}
    for skill_file in sorted(root.glob(f"*/{SKILL_FILE}")):
        text = skill_file.read_text(encoding="utf-8")
        for name, content in sources.items():
            if f"references/{name}" in text:
                copies[skill_file.parent / "references" / name] = content
    return copies


def orphaned_shared_copies(root: Path) -> list[Path]:
    """Copies of a shared file in a skill whose `SKILL.md` no longer names it."""
    shared = root / SHARED_DIRECTORY
    names = {path.name for path in shared.glob("*") if path.is_file()}
    wanted = shared_reference_copies(root)
    return sorted(
        path
        for skill_file in root.glob(f"*/{SKILL_FILE}")
        for name in names
        if (path := skill_file.parent / "references" / name).is_file() and path not in wanted
    )


def stale_shared_copies(root: Path) -> list[Path]:
    """Copies that are missing or differ from their source, and copies no skill asks for any more."""
    missing = [
        path for path, content in shared_reference_copies(root).items()
        if not path.is_file() or path.read_bytes() != content
    ]
    return sorted([*missing, *orphaned_shared_copies(root)])


def write_shared_copies(root: Path) -> None:
    for path, content in shared_reference_copies(root).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for path in orphaned_shared_copies(root):
        path.unlink()
