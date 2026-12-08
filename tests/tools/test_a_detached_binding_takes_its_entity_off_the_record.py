"""Detaching a binding takes its entity off the diagram's record, where nothing else binds it.

`artifact_edit_diagram(mode='detach-binding')` removed the binding from a sequence diagram's lifeline and
left its target in `entity-ids-used`. The diagram no longer drew the entity, a sync kept it (a re-render
respells the lists, it does not shrink them), verification reported nothing — and deleting the entity
was refused because the diagram still named it. Met merging two elements of a copy of the self-model,
one of which a sequence lifeline was bound to.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.artifact_id import stable_id
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _component(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _sequence(repo: Path, *bound: tuple[str, str]) -> tuple[str, Path]:
    """A sequence of one message between two lifelines, each bound as *bound* says (lifeline, entity)."""
    targets = dict(bound)
    lifelines = [
        {"id": lifeline, "label": lifeline.title(), "participant_type": "participant",
         **({"binding": {"target": {"entity_id": targets[lifeline]}}} if lifeline in targets else {})}
        for lifeline in ("caller", "callee")
    ]
    made = mcp.artifact_create_diagram(
        diagram_type="sequence", name="Ask",
        diagram_entities={"lifeline": lifelines, "message": [{"id": "m1", "label": "ask", "arrow": "sync"}]},
        diagram_connections=[
            {"id": "c1", "conn_type": "seq-from", "source": "m1", "target": "caller"},
            {"id": "c2", "conn_type": "seq-to", "source": "m1", "target": "callee"},
        ],
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], str(made["verification"])[-900:]
    diagram = str(made["artifact_id"])
    return diagram, next((repo / "diagram-catalog" / "diagrams").rglob(f"{diagram}.puml"))


def _detach(repo: Path, diagram: str, path: Path, entity: str) -> dict[str, object]:
    binding = next(b for b in parse_diagram_file(path).bindings if b.target.entity_id == entity)
    return mcp.artifact_edit_diagram(
        artifact_id=diagram, mode="detach-binding", binding_id=binding.id, dry_run=False, repo_root=str(repo),
    )


def _recorded(path: Path) -> set[str]:
    return {stable_id(str(item)) for item in parse_diagram_file(path).frontmatter.get("entity-ids-used") or []}


def test_a_detached_binding_s_entity_is_no_longer_recorded_and_can_be_deleted(repo: Path) -> None:
    caller, callee = _component(repo, "Request Sender"), _component(repo, "Request Handler")
    diagram, path = _sequence(repo, ("caller", caller), ("callee", callee))

    assert _detach(repo, diagram, path, caller)["wrote"]

    assert _recorded(path) == {stable_id(callee)}
    deleted = mcp.artifact_delete_entity(artifact_id=caller, dry_run=False, repo_root=str(repo))
    assert deleted["wrote"], deleted


def test_the_entities_still_bound_stay_recorded(repo: Path) -> None:
    caller, callee = _component(repo, "Request Sender"), _component(repo, "Request Handler")
    diagram, path = _sequence(repo, ("caller", caller), ("callee", callee))

    _detach(repo, diagram, path, caller)
    mcp.artifact_edit_diagram(artifact_id=diagram, puml="auto-sync", dry_run=False, repo_root=str(repo))

    assert stable_id(callee) in _recorded(path)
    assert stable_id(caller) not in _recorded(path)
