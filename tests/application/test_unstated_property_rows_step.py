"""Format 10: an entity's Properties rows with an empty value are removed — detect, apply, the
placeholder a table left empty takes, idempotence, and that no other byte moves.

An empty cell states nothing and the write path has not written one since 0.13.0; a file of the
earlier shape made its first edit, whatever it changed, rewrite the table as well.
"""

from __future__ import annotations

from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.steps.unstated_property_rows import UnstatedPropertyRowsStep
from src.domain.repository.properties_section import read_properties, without_unstated_values
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)

_REL = "model/motivation/requirement/REQ@1.abc.r1.md"
_HEAD = "---\nartifact-id: REQ@1.abc.r1\nartifact-type: requirement\nname: R1\nextra-unknown-field: keep-me\n---\n\n"
_BODY = "<!-- §content -->\n\n## R1\n\nA rule.\n\n## Properties\n\n| Attribute | Value |\n|---|---|\n"
_TAIL = "\n## Notes\n\n| Kept | |\n\n<!-- §display -->\n"
_MIXED = _HEAD + _BODY + "| Category | |\n| Owner | Finance |\n| Priority |  |\n" + _TAIL
_ALL_EMPTY = _HEAD + _BODY + "| Category | |\n| Priority | |\n" + _TAIL


def _applied(tmp_path: Path, content: str) -> str:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    registry = StepRegistry()
    registry.register(UnstatedPropertyRowsStep())
    apply_repository(
        FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path), registry=registry,
        software_version="0.0.0-test",
    )
    return path.read_text(encoding="utf-8")


def test_the_empty_rows_go_and_no_other_byte_moves(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _MIXED)

    assert rewritten == _HEAD + _BODY + "| Owner | Finance |\n" + _TAIL
    assert read_properties(rewritten) == {"Owner": "Finance"}


def test_a_table_left_empty_takes_the_placeholder_row(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _ALL_EMPTY)

    assert rewritten == _HEAD + _BODY + "| (none) | (none) |\n" + _TAIL
    assert read_properties(rewritten) == {}


def test_a_file_that_states_every_value_is_not_reported(tmp_path: Path) -> None:
    stated = _HEAD + _BODY + "| Owner | Finance |\n" + _TAIL
    path = tmp_path / _REL
    path.parent.mkdir(parents=True)
    path.write_text(stated, encoding="utf-8")

    assert UnstatedPropertyRowsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []
    assert without_unstated_values(stated) is None


def test_the_finding_names_the_rows(tmp_path: Path) -> None:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True)
    path.write_text(_MIXED, encoding="utf-8")

    (finding,) = UnstatedPropertyRowsStep().detect(FilesystemRepoUpgradeView(tmp_path))

    assert finding.location == _REL
    assert "Category, Priority" in finding.description


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    once = _applied(tmp_path, _MIXED)

    assert _applied(tmp_path, once) == once
    assert UnstatedPropertyRowsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []
