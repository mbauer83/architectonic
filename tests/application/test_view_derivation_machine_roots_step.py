"""Format 9: a stored `viewpoint_execution` derivation loses its `repo_roots` — detect, apply, scope,
idempotence, and that nothing but the key's own lines moves.

Earlier releases stored the parameter a caller stated, an absolute path of the authoring machine.
"""

from __future__ import annotations

from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.steps.view_derivation_machine_roots import (
    ViewDerivationMachineRootsStep,
)
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_REL = "diagram-catalog/diagrams/CC@1.abc.c1.puml"
_ROOTS_LINES = """\
    repo_roots:
    - /srv/elsewhere/engagements/ENG-X/architecture-repository
    - /srv/elsewhere/enterprise-repository
"""
_DIAGRAM = f"""\
---
artifact-id: CC@1.abc.c1
artifact-type: diagram
name: C1
diagram-type: c4-component
view_derivations:
- id: scope
  strategy: viewpoint_execution
  strategy_version: 1
  source_model_snapshot:
    repo_scope: both
  parameters:
{_ROOTS_LINES}    query:
      query_schema: 1
  selection:
    included_entity_ids:
    - APP@1.aaa.one
  generated_at:   '2026-08-17T14:00:00Z'
extra-unknown-field: keep-me
---
@startuml c1
' repo_roots: a comment in the body is not frontmatter
@enduml
"""
_ONLY_PARAMETER = _DIAGRAM.replace("    query:\n      query_schema: 1\n", "")
_FLOW_STYLE = _DIAGRAM.replace(
    f"  parameters:\n{_ROOTS_LINES}    query:\n      query_schema: 1\n",
    "  parameters: {repo_roots: [/srv/elsewhere], query: {query_schema: 1}}\n",
)
_ANOTHER_STRATEGY = _DIAGRAM.replace("strategy: viewpoint_execution", "strategy: local_neighborhood")


def _setup(tmp_path: Path, content: str = _DIAGRAM) -> Path:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    return path


def _applied(tmp_path: Path, content: str) -> str:
    path = _setup(tmp_path, content)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = ViewDerivationMachineRootsStep()
    step.apply(view, writer, step.detect(view))
    return path.read_text(encoding="utf-8")


def _derivation(text: str) -> dict:
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    (derivation,) = parse_yaml(reading.text)["view_derivations"]
    return derivation


def test_a_derivation_storing_machine_roots_is_found(tmp_path: Path) -> None:
    _setup(tmp_path)

    (finding,) = ViewDerivationMachineRootsStep().detect(FilesystemRepoUpgradeView(tmp_path))

    assert finding.auto_migratable and finding.location == _REL
    assert "1 view derivation store 'repo_roots'" in finding.description


def test_a_parameter_of_that_name_on_another_strategy_is_left_alone(tmp_path: Path) -> None:
    _setup(tmp_path, _ANOTHER_STRATEGY)

    assert ViewDerivationMachineRootsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_applying_removes_the_keys_own_lines_and_no_other_byte(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _DIAGRAM)

    assert rewritten == _DIAGRAM.replace(_ROOTS_LINES, "")
    assert _derivation(rewritten)["parameters"] == {"query": {"query_schema": 1}}


def test_parameters_left_with_nothing_stay_a_mapping(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _ONLY_PARAMETER)

    assert rewritten == _ONLY_PARAMETER.replace(f"  parameters:\n{_ROOTS_LINES}", "  parameters: {}\n")
    assert _derivation(rewritten)["parameters"] == {}


def test_a_block_the_lines_cannot_be_cut_from_is_written_again_alone(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _FLOW_STYLE)

    derivation = _derivation(rewritten)
    assert derivation["parameters"] == {"query": {"query_schema": 1}}
    assert derivation["selection"] == {"included_entity_ids": ["APP@1.aaa.one"]}
    before, after = _FLOW_STYLE.split("view_derivations:"), rewritten.split("view_derivations:")
    assert after[0] == before[0]
    assert after[1].endswith(before[1][before[1].index("extra-unknown-field") :])


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    _setup(tmp_path)
    registry = StepRegistry()
    registry.register(ViewDerivationMachineRootsStep())
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    first = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")
    second = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")

    assert first.applied_steps_after == ("d17-view-derivation-machine-roots",)
    assert second.results == ()


def test_step_conformance_harness(tmp_path: Path) -> None:
    _setup(tmp_path)

    assert_step_preserves_unknown_content(
        ViewDerivationMachineRootsStep(),
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        location=_REL,
        unknown_marker="extra-unknown-field: keep-me",
    )
