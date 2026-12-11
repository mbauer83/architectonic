"""Diagrams a test writes into a repository of its own, to change one part of and read the file back."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from src.infrastructure.mcp import mcp_artifact_server as mcp


def repository(root: Path) -> Path:
    repo = root / "engagements" / "ENG-T" / "architecture-repository"
    (repo / "model").mkdir(parents=True)
    (repo / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return repo


def made(answer: dict[str, Any]) -> str:
    assert answer["wrote"] is True, answer
    return str(answer["artifact_id"])


def entity(repo: Path, artifact_type: str, name: str) -> str:
    return made(mcp.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(repo)))


def sequence(repo: Path, *, messages: int) -> str:
    """A sequence diagram of four lifelines, the first bound to a component, and *messages* calls between them."""
    gateway = entity(repo, "application-component", "Gateway")
    lifelines = [
        {"id": "l0", "label": "Gateway", "binding": {"target": {"entity_id": gateway}}},
        *({"id": f"l{number}", "label": f"Service {number}"} for number in range(1, 4)),
    ]
    calls = [{"id": f"m{number}", "label": f"call number {number}"} for number in range(messages)]
    connections = [
        {"id": f"{end}{number}", "conn_type": kind, "source": f"m{number}", "target": f"l{(number + shift) % 4}"}
        for number in range(messages) for end, kind, shift in (("f", "seq-from", 0), ("t", "seq-to", 1))
    ]
    return made(mcp.artifact_create_diagram(
        diagram_type="sequence", name="A long exchange", diagram_entities={"lifeline": lifelines, "message": calls},
        diagram_connections=connections, dry_run=False, repo_root=str(repo),
    ))


def stored_text(repo: Path, diagram: str) -> str:
    path = next((repo / "diagram-catalog").rglob(f"{diagram.split('.')[0]}*.puml"))
    return path.read_text(encoding="utf-8")


def stored(repo: Path, diagram: str) -> dict[str, Any]:
    return yaml.safe_load(stored_text(repo, diagram).split("---\n")[1])


def errors(answer: dict[str, Any]) -> list[dict[str, Any]]:
    return [issue for issue in (answer.get("verification") or {}).get("issues", []) if issue["severity"] == "error"]
