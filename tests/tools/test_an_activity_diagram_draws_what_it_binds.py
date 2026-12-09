"""An activity diagram draws a model element by a lane or a step bound to it, and E309 reads it so.

An activity body is rendered from the diagram's own steps: it names each lane and step by its
diagram-local id (`[[arch://a1 Label]]`) and has nowhere to declare a model element's display alias. The
pair is held here as a round trip — what the activity writer emits for a bound lane and a bound step,
the verifier accepts — and over what the notation permits, a binding on either kind of part.

An entity the diagram records and binds no part to is not drawn, and E309 says so. Its sentence used
to tell the author to declare the alias in the body, which an activity diagram cannot do; it names
binding a part as a way to draw the entity, and taking it off the record as the other.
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


def _element(repo: Path, artifact_type: str, name: str) -> str:
    made = mcp.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(repo))
    assert made["wrote"], made
    return str(made["artifact_id"])


def _activity(repo: Path, lane_entity: str, step_entity: str, **stated: object) -> dict:
    return mcp.artifact_create_diagram(
        diagram_type="activity", name="Handle a Request",
        diagram_entities={
            "swimlane": [{"id": "ln1", "label": "Handler", "binding": {"target": {"entity_id": lane_entity}}}],
            "action": [
                {"id": "a1", "label": "Receive", "binding": {"target": {"entity_id": step_entity}}},
                {"id": "a2", "label": "Answer"},
            ],
        },
        diagram_connections=[
            {"id": "c1", "conn_type": "step-in-lane", "source": "a1", "target": "ln1"},
            {"id": "c2", "conn_type": "step-in-lane", "source": "a2", "target": "ln1"},
            {"id": "c3", "conn_type": "step-flow", "source": "a1", "target": "a2"},
        ],
        dry_run=False, repo_root=str(repo),
        **stated,  # type: ignore[arg-type]
    )


def _e309(verification: dict) -> list[str]:
    return [issue["message"] for issue in verification["issues"] if issue["code"] == "E309"]


def test_what_the_activity_writer_emits_for_a_bound_lane_and_step_the_verifier_accepts(repo: Path) -> None:
    handler = _element(repo, "application-component", "Request Handler")
    receive = _element(repo, "function", "Receive a Request")

    made = _activity(repo, handler, receive)

    assert made["wrote"], made["verification"]
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{made['artifact_id']}.puml"))
    body = path.read_text(encoding="utf-8")
    recorded = body.split("entity-ids-used:")[1].split("diagram-entities:")[0]
    assert handler in recorded and receive in recorded, "the writer records the elements its parts are bound to"
    assert "arch://ln1" in body and "arch://a1" in body, "and draws them as its own lane and step"
    assert "APP_" + handler.split(".")[1] not in body.split("@startuml")[1], "under no model alias"
    verified = asyncio.run(mcp.artifact_verify(str(path), repo_root=str(repo), repo_scope="engagement"))
    assert _e309(verified) == [], verified


def test_an_entity_an_activity_diagram_records_and_binds_nothing_to_is_reported_with_a_remedy_it_has(
    repo: Path,
) -> None:
    handler = _element(repo, "application-component", "Request Handler")
    receive = _element(repo, "function", "Receive a Request")
    unbound = _element(repo, "application-component", "Bystander")
    made = _activity(repo, handler, receive)
    assert made["wrote"], made["verification"]
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{made['artifact_id']}.puml"))
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("entity-ids-used:\n", f"entity-ids-used:\n- {unbound}\n", 1), encoding="utf-8")

    verified = asyncio.run(mcp.artifact_verify(str(path), repo_root=str(repo), repo_scope="engagement"))

    reported = _e309(verified)
    assert len(reported) == 1 and unbound in reported[0], verified
    assert "bind a part to it" in reported[0], "an activity body has nowhere to declare an alias"
    assert "take it off entity-ids-used" in reported[0]
