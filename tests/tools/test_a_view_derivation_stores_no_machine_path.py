"""A view derivation is stored without the parameters its strategy declares unstored, and what is
stored is what a refresh reads.

`viewpoint_execution` once read the repository it derives from out of `parameters.repo_roots`, so
callers stated it and the write stored an absolute path of the authoring machine in the diagram.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.derivation.stored_parameters import derivations_as_stored
from src.application.derivation.strategy_registry import DerivationStrategyCatalogBuilder
from src.domain.relationships.derivation_types import StrategySpec
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, name: str) -> str:
    result = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, summary=f"Summary for {name}",
        dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result
    return str(result["artifact_id"])


def _derivation(repo: Path) -> dict[str, object]:
    return {
        "id": "scope",
        "strategy": "viewpoint_execution",
        "strategy_version": 1,
        "source_model_snapshot": {"repo_scope": "engagement"},
        "parameters": {"repo_roots": [str(repo)], "query": {}},
    }


def _created(repo: Path, entity_ids: list[str]) -> dict[str, object]:
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Derived View", entity_ids=entity_ids,
        view_derivations=[_derivation(repo)], dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"], created
    return created


def _stored_parameters(path: Path) -> list[dict[str, object]]:
    return [derivation.parameters for derivation in parse_diagram_file(path).view_derivations]


def test_a_new_diagram_stores_the_derivation_without_the_machine_path(repo: Path) -> None:
    created = _created(repo, [_entity(repo, "One")])

    path = repo / str(created["path"])
    assert _stored_parameters(path) == [{"query": {}}]
    assert str(repo) not in path.read_text(encoding="utf-8")
    assert any("'repo_roots' is not stored" in str(warning) for warning in created["warnings"])


def test_an_edit_restating_the_derivation_stores_it_without_the_machine_path(repo: Path) -> None:
    created = _created(repo, [_entity(repo, "One")])

    edited = mcp.artifact_edit_diagram(
        artifact_id=str(created["artifact_id"]), view_derivations=[_derivation(repo)],
        dry_run=False, repo_root=str(repo),
    )

    assert edited["wrote"], edited
    assert _stored_parameters(repo / str(edited["path"])) == [{"query": {}}]
    assert any("'repo_roots' is not stored" in str(warning) for warning in edited["warnings"])


def test_a_refresh_derives_from_what_the_write_stored(repo: Path) -> None:
    """The pair: the derivation as the write leaves it is one the reader refreshes from."""
    first = _entity(repo, "One")
    created = _created(repo, [first])
    second = _entity(repo, "Two")

    diff = mcp.artifact_edit_diagram(
        artifact_id=str(created["artifact_id"]), mode="refresh-derivation", derivation_id="scope",
        dry_run=True, repo_root=str(repo),
    )

    assert second in str(diff), diff
    assert first not in str(diff.get("removed_entity_ids", [])), diff


def test_the_rule_is_the_strategys_declaration_and_names_no_parameter_itself() -> None:
    builder = DerivationStrategyCatalogBuilder()
    builder.register(StrategySpec("here", 1, frozenset(), unstored_parameters=frozenset({"where_it_runs"})))
    builder.register(StrategySpec("anywhere", 1, frozenset()))
    stated: list[dict[str, object]] = [
        {"id": "a", "strategy": "here", "strategy_version": 1, "parameters": {"where_it_runs": "/x", "depth": 2}},
        {"id": "b", "strategy": "anywhere", "strategy_version": 1, "parameters": {"where_it_runs": "/x"}},
        {"id": "c", "strategy": "unregistered", "strategy_version": 1, "parameters": {"where_it_runs": "/x"}},
    ]

    stored = derivations_as_stored(stated, builder.build())

    assert stored.derivations is not None
    assert [derivation["parameters"] for derivation in stored.derivations] == [
        {"depth": 2}, {"where_it_runs": "/x"}, {"where_it_runs": "/x"},
    ]
    assert len(stored.warnings) == 1 and "'a'" in stored.warnings[0] and "'where_it_runs'" in stored.warnings[0]
