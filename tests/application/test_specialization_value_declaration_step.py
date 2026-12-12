"""Format 18: an entity frontmatter schema a repository holds as an earlier release shipped it — `specialization`
declared a string — takes the shipped declaration, one slug or a list, so an entity carrying two specializations
no longer warns W041 about its own write. An operator's own declaration is kept, applying twice changes nothing,
and the copy brought in line is not reported as customised."""

from __future__ import annotations

import json
from pathlib import Path

from src.application.artifacts.schema import validate_against_schema
from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.evaluate import evaluate_repository
from src.application.repository_upgrade.registry import DEFAULT_REGISTRY, StepRegistry
from src.application.repository_upgrade.steps.specialization_value_declaration import (
    SpecializationValueDeclarationStep,
)
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter

_ENTITY = "frontmatter.entity.schema.json"
_TWO = {
    "artifact-id": "APP@1.abc.x", "artifact-type": "collaboration", "name": "X", "version": "0.1.0",
    "status": "draft", "last-updated": "2026-12-12", "specialization": ["one", "two"],
}


def _hold(root: Path, schema: dict) -> Path:
    path = root / ".arch-repo" / "schemata" / _ENTITY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return path


def _apply(root: Path, registry: StepRegistry | None = None) -> None:
    if registry is None:
        registry = StepRegistry()
        registry.register(SpecializationValueDeclarationStep())
    apply_repository(
        FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root), registry=registry,
        software_version="0.0.0-test",
    )


def _as_shipped_before() -> dict:
    shipped = DEFAULT_SCHEMATA[_ENTITY]
    return {**shipped, "properties": {**shipped["properties"], "specialization": {"type": "string"}}}


def test_the_shipped_schema_permits_what_the_writer_writes_for_one_and_for_several() -> None:
    schema = DEFAULT_SCHEMATA[_ENTITY]

    assert validate_against_schema(_TWO, schema) == []
    assert validate_against_schema({**_TWO, "specialization": "one"}, schema) == []
    assert validate_against_schema({**_TWO, "specialization": 3}, schema) != []


def test_a_held_copy_as_shipped_before_takes_the_shipped_declaration(tmp_path: Path) -> None:
    path = _hold(tmp_path, _as_shipped_before())
    assert validate_against_schema(_TWO, _as_shipped_before()) != [], "the fixture is the warned state"

    _apply(tmp_path)

    assert json.loads(path.read_text(encoding="utf-8")) == DEFAULT_SCHEMATA[_ENTITY]


def test_an_operators_own_declaration_is_kept_and_applying_twice_changes_nothing(tmp_path: Path) -> None:
    own = {"type": "string", "enum": ["ours"]}
    path = _hold(tmp_path, {"type": "object", "properties": {"specialization": own}})

    _apply(tmp_path)
    _apply(tmp_path)

    assert json.loads(path.read_text(encoding="utf-8"))["properties"] == {"specialization": own}
    assert SpecializationValueDeclarationStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_a_brought_in_line_schema_is_not_reported_as_customised(tmp_path: Path) -> None:
    _hold(tmp_path, _as_shipped_before())

    _apply(tmp_path, DEFAULT_REGISTRY)
    after = evaluate_repository(FilesystemRepoUpgradeView(tmp_path), registry=DEFAULT_REGISTRY, software_version="0")

    assert not [r for r in after.results if _ENTITY in r.finding.finding_id]
