"""Format 14: a role schema a repository holds from before B160 gains `Assurance Clearance`, checked against the
TLP 2.0 levels — added after what the file declares, nothing it declares changed, idempotent, and brought in
line with the shipped role schema so it is not reported as customised. A role stating a level validates; one
stating something else is told the levels."""

from __future__ import annotations

import json
from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.evaluate import evaluate_repository
from src.application.repository_upgrade.registry import DEFAULT_REGISTRY, StepRegistry
from src.application.repository_upgrade.steps.assurance_clearance_declaration import (
    AssuranceClearanceDeclarationStep,
)
from src.application.verification._verifier_rules_schema import stated_property_issues
from src.domain.assurance.classification import TLP_ALIASES, TLP_ORDER
from src.domain.repository.repo_default_attribute_schemata import ASSURANCE_CLEARANCE
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter

_ROLE = "attributes.role.schema.json"


def _hold(root: Path, schema: dict) -> Path:
    path = root / ".arch-repo" / "schemata" / _ROLE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return path


def _apply(root: Path, registry: StepRegistry | None = None) -> None:
    if registry is None:
        registry = StepRegistry()
        registry.register(AssuranceClearanceDeclarationStep())
    apply_repository(
        FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root), registry=registry,
        software_version="0.0.0-test",
    )


def _before_the_clearance() -> dict:
    shipped = DEFAULT_SCHEMATA[_ROLE]
    return {**shipped, "properties": {k: v for k, v in shipped["properties"].items() if k != ASSURANCE_CLEARANCE}}


def test_the_levels_are_the_domains_order_each_followed_by_its_older_name() -> None:
    declared = DEFAULT_SCHEMATA[_ROLE]["properties"][ASSURANCE_CLEARANCE]["enum"]

    assert [level for level in declared if level not in TLP_ALIASES] == list(TLP_ORDER)
    assert declared.index("TLP:WHITE") == declared.index("TLP:CLEAR") + 1


def test_a_role_schema_from_before_gains_the_declaration_after_what_it_declares(tmp_path: Path) -> None:
    path = _hold(tmp_path, _before_the_clearance())

    _apply(tmp_path)

    properties = json.loads(path.read_text(encoding="utf-8"))["properties"]
    assert list(properties)[-1] == ASSURANCE_CLEARANCE
    assert json.loads(path.read_text(encoding="utf-8")) == DEFAULT_SCHEMATA[_ROLE]


def test_an_operators_own_declaration_is_kept_and_applying_twice_changes_nothing(tmp_path: Path) -> None:
    own = {"type": "string", "description": "Our own words."}
    path = _hold(tmp_path, {"type": "object", "properties": {ASSURANCE_CLEARANCE: own}})

    _apply(tmp_path)
    _apply(tmp_path)

    assert json.loads(path.read_text(encoding="utf-8"))["properties"] == {ASSURANCE_CLEARANCE: own}
    assert AssuranceClearanceDeclarationStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_a_brought_in_line_schema_is_not_reported_as_customised(tmp_path: Path) -> None:
    _hold(tmp_path, _before_the_clearance())

    _apply(tmp_path, DEFAULT_REGISTRY)
    after = evaluate_repository(FilesystemRepoUpgradeView(tmp_path), registry=DEFAULT_REGISTRY, software_version="0")

    assert not [r for r in after.results if _ROLE in r.finding.finding_id]


def test_a_role_stating_a_level_validates_and_one_stating_prose_is_told_the_levels() -> None:
    def issues(value: str) -> list[str]:
        return [issue.code for issue in stated_property_issues(
            {ASSURANCE_CLEARANCE: value}, DEFAULT_SCHEMATA[_ROLE], artifact_type="role", attribute_types={}, loc="x",
        )]

    assert issues("TLP:AMBER+STRICT") == [] and issues("TLP:WHITE") == []
    assert issues("Granted per person on the deployment") == ["W042"]
