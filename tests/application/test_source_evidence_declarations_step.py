"""Format 12: a repository's schemata that predate the source-evidence block and `Lifecycle State` gain
their declarations — added after what the file declares, nothing it declares changed, idempotent, and
a file the repository does not hold left to `default-schemata-ensure`."""

from __future__ import annotations

import json
from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.evaluate import evaluate_repository
from src.application.repository_upgrade.registry import DEFAULT_REGISTRY, StepRegistry
from src.application.repository_upgrade.steps.source_evidence_declarations import SourceEvidenceDeclarationsStep
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)

_SCHEMATA = ".arch-repo/schemata"
_NODE = "attributes.technology-node.schema.json"
_SERVING = "connection-metadata.archimate-serving.schema.json"


def _hold(root: Path, name: str, schema: dict) -> Path:
    path = root / _SCHEMATA / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return path


def _apply(root: Path, registry: StepRegistry | None = None) -> None:
    if registry is None:
        registry = StepRegistry()
        registry.register(SourceEvidenceDeclarationsStep())
    apply_repository(
        FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root), registry=registry,
        software_version="0.0.0-test",
    )


def _before_the_block(name: str) -> dict:
    """The shipped schema as a release before 0.14.0 wrote it: without the fragment's declarations."""
    shipped = DEFAULT_SCHEMATA[name]
    fragment = {"Source Repository", "Source Revision", "Source Paths", "Lifecycle State"}
    return {**shipped, "properties": {k: v for k, v in shipped["properties"].items() if k not in fragment}}


def test_a_schema_written_before_the_block_becomes_the_shipped_one(tmp_path: Path) -> None:
    path = _hold(tmp_path, _NODE, _before_the_block(_NODE))

    _apply(tmp_path)

    assert json.loads(path.read_text(encoding="utf-8")) == DEFAULT_SCHEMATA[_NODE]


def test_a_relationship_schema_gains_the_three_keys(tmp_path: Path) -> None:
    path = _hold(tmp_path, _SERVING, {"type": "object", "properties": {}})

    _apply(tmp_path)

    assert set(json.loads(path.read_text(encoding="utf-8"))["properties"]) == {
        "Source Repository", "Source Revision", "Source Paths",
    }


def test_what_the_repository_declares_is_kept(tmp_path: Path) -> None:
    own = {"type": "string", "enum": ["Idea", "Live"], "description": "Our own stages."}
    held = {"type": "object", "properties": {"Owner": {"type": "string"}, "Lifecycle State": own}}
    path = _hold(tmp_path, _NODE, held)

    _apply(tmp_path)

    properties = json.loads(path.read_text(encoding="utf-8"))["properties"]
    assert list(properties)[:2] == ["Owner", "Lifecycle State"]
    assert properties["Lifecycle State"] == own
    assert "Source Paths" in properties


def test_applying_twice_changes_nothing(tmp_path: Path) -> None:
    path = _hold(tmp_path, _NODE, _before_the_block(_NODE))
    _apply(tmp_path)
    once = path.read_text(encoding="utf-8")

    _apply(tmp_path)

    assert path.read_text(encoding="utf-8") == once
    assert SourceEvidenceDeclarationsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_a_schema_the_repository_does_not_hold_is_not_this_steps(tmp_path: Path) -> None:
    (tmp_path / _SCHEMATA).mkdir(parents=True)

    assert SourceEvidenceDeclarationsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_a_brought_in_line_schema_is_not_reported_as_customised(tmp_path: Path) -> None:
    _hold(tmp_path, _NODE, _before_the_block(_NODE))

    _apply(tmp_path, DEFAULT_REGISTRY)
    after = evaluate_repository(FilesystemRepoUpgradeView(tmp_path), registry=DEFAULT_REGISTRY, software_version="0")

    assert not [r for r in after.results if _NODE in r.finding.finding_id]
