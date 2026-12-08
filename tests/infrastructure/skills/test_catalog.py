"""A skill is read as a directory: its frontmatter by the one reader of that fence, and every file with its bytes."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.infrastructure.skills.catalog import CONTRIBUTOR_SKILLS, SERVED_SKILLS, read_skill, read_skills


def _skill(root: Path, name: str, frontmatter: str, files: dict[str, bytes] | None = None) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text(f"---\n{frontmatter}---\n\n# Body\n", encoding="utf-8")
    for path, content in (files or {}).items():
        (directory / path).parent.mkdir(parents=True, exist_ok=True)
        (directory / path).write_bytes(content)
    return directory


def test_a_skill_carries_its_frontmatter_whole_and_every_file_with_its_digest(tmp_path: Path) -> None:
    directory = _skill(
        tmp_path, "look-up", "name: look-up\ndescription: >\n  Answer questions.\nlicense: MIT\n",
        {"references/example.md": b"An example.\n", "scripts/__pycache__/x.pyc": b"\0"},
    )

    skill = read_skill(directory)

    assert skill.frontmatter == {"name": "look-up", "description": "Answer questions.\n", "license": "MIT"}
    assert [entry.path for entry in skill.files] == ["SKILL.md", "references/example.md"]
    example = skill.file("references/example.md")
    assert example is not None
    assert example.digest == f"sha256:{hashlib.sha256(b'An example.\n').hexdigest()}"


def test_a_skill_named_apart_from_its_directory_is_refused(tmp_path: Path) -> None:
    directory = _skill(tmp_path, "look-up", "name: lookup\ndescription: Answer.\n")

    with pytest.raises(ValueError, match="its directory is 'look-up'"):
        read_skill(directory)


def test_a_skill_without_a_description_is_refused(tmp_path: Path) -> None:
    directory = _skill(tmp_path, "look-up", "name: look-up\n")

    with pytest.raises(ValueError, match="needs a name and a description"):
        read_skill(directory)


def test_a_directory_without_skills_reads_as_none(tmp_path: Path) -> None:
    assert read_skills(tmp_path / "absent") == []


def test_the_product_and_contributor_skills_are_apart() -> None:
    served = {skill.name for skill in read_skills(SERVED_SKILLS)}
    contributed = {skill.name for skill in read_skills(CONTRIBUTOR_SKILLS)}

    assert served and contributed and not served & contributed


def test_the_image_carries_the_served_skills_and_not_the_contributor_skills() -> None:
    """The read mounts serve `skills/` from the source tree's root, which is `/app` in the image."""
    dockerfile = (SERVED_SKILLS.parent / "Dockerfile").read_text(encoding="utf-8")
    runtime = dockerfile.split("AS runtime", 1)[1]

    assert f"COPY {SERVED_SKILLS.name}/ /app/{SERVED_SKILLS.name}/" in runtime
    assert f"COPY {CONTRIBUTOR_SKILLS.name}/" not in dockerfile
