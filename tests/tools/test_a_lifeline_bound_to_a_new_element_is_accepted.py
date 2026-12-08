"""A sequence lifeline bound to an element the write path has just made is accepted.

E309 holds that an entity a diagram records is declared in its body under the entity's display alias.
That is a rule about bodies written in declarations. A sequence body names its lifelines by their
diagram-local ids, so the alias of an entity a lifeline is bound to is never in it — and every entity the
current write path makes carries one. A sequence with a lifeline bound to such an element was refused
(E309) at creation; the self-model's own sequences passed only because they record short ids, which the
rule's file lookup does not find. Met building a sequence over two elements of a copy of the self-model.

The rule now asks the diagram type whether its body declares the elements, as the duplicate-declaration
rule (E318) already did, and an ArchiMate body that omits an alias is still refused.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp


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


def test_a_lifeline_bound_to_a_new_element_is_accepted(repo: Path) -> None:
    sender, handler = _component(repo, "Request Sender"), _component(repo, "Request Handler")
    lifelines = [
        {"id": "caller", "label": "Caller", "binding": {"target": {"entity_id": sender}}},
        {"id": "callee", "label": "Callee", "binding": {"target": {"entity_id": handler}}},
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

    assert made["wrote"], made["verification"]


def test_an_archimate_body_that_omits_a_recorded_alias_is_still_refused(repo: Path) -> None:
    """The rule still holds where the body declares the elements: a file edited by hand to drop one."""
    sender, handler = _component(repo, "Request Sender"), _component(repo, "Request Handler")
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Pair", entity_ids=[sender, handler], dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made["verification"]
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{made['artifact_id']}.puml"))
    alias = "APP_" + handler.split(".")[1]
    path.write_text(
        "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if alias not in line) + "\n",
        encoding="utf-8",
    )

    verified = asyncio.run(mcp.artifact_verify(str(path), repo_root=str(repo), repo_scope="engagement"))

    assert any(issue["code"] == "E309" for issue in verified["issues"]), verified
