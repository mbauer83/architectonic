"""An edit that states only metadata leaves a scope-bound view's drawing as it is stored.

A view bound to a scope (`bindings: scoped-by`) is derived from the model when it is refreshed. Stating
who it is for or what it answers is not a refresh: an author writing a purpose line does not expect the
view to draw what the model has gained since it was last drawn. The view here is stored with a body that
draws nothing although its scope is in the model, so any re-derivation shows in the body. (It carries a
title because every written diagram does: the file format adds one where a body has none.)
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp

_ID = "CSC@1777000001.tscp.platform-context"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _scope_bound_view(repo: Path) -> Path:
    scope = mcp.artifact_create_entity(
        artifact_type="application-component", name="Platform", dry_run=False, repo_root=str(repo),
    )["artifact_id"]
    path = repo / "diagram-catalog" / "diagrams" / f"{_ID}.puml"
    path.write_text(f"""\
---
artifact-id: {_ID}
artifact-type: diagram
diagram-type: c4-system-context
name: "Platform context"
version: 0.1.0
status: draft
last-updated: '2026-01-01T00:00:00Z'
entity-ids-used: []
connection-ids-used: []
diagram-entities: {{}}
bindings:
- id: bind-scope
  subject:
    kind: diagram
  correspondence_kind: scoped-by
  target:
    entity_id: {scope}
---
@startuml platform-context
title Platform context
@enduml
""", encoding="utf-8")
    return path


def _body(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("\n---\n", 1)[1]


@pytest.mark.parametrize("metadata", [
    {"stakeholders": ["Operators"]},
    {"concerns": ["Who runs the platform"]},
    {"keywords": ["platform"]},
    {"status": "active"},
])
def test_the_drawing_is_kept(repo: Path, metadata: dict[str, object]) -> None:
    path = _scope_bound_view(repo)
    before = _body(path)

    answer = mcp.artifact_edit_diagram(artifact_id=_ID, dry_run=False, repo_root=str(repo), **metadata)

    assert answer["wrote"], answer
    assert _body(path) == before

