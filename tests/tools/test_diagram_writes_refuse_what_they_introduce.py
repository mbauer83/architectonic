"""A diagram write is refused for a structure rule it breaks, and only where the write broke it (Q3).

Every write of a diagram's own content — create, edit, the canvas save — runs the type's declared
structure over the stored content and over the result, and refuses a refusing finding only the result
has, under the rule's code and naming its nodes. A rule the stored diagram already broke stays the
verifier's warning: an unrelated edit of such a diagram is written. A new diagram starts with what its
type asks a minimum of, on every surface (two lanes for an activity diagram, Q2).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from src.infrastructure.mcp import mcp_artifact_server as mcp

_LANES = [{"id": "you", "label": "You"}, {"id": "sys", "label": "System"}]


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _in_lane(step: str, lane: str = "you") -> dict[str, str]:
    return {"id": f"{step}-lane", "conn_type": "step-in-lane", "source": step, "target": lane}


def _create(repo: Path, entities: dict[str, Any] | None, connections: list[dict[str, Any]] | None = None,
            *, dry_run: bool = False) -> dict[str, Any]:
    return mcp.artifact_create_diagram(
        diagram_type="activity", name="Ordering", artifact_id="ACT@1790000000.OrdrAb.ordering",
        diagram_entities=entities, diagram_connections=connections, dry_run=dry_run, repo_root=str(repo),
    )


def _errors(result: dict[str, Any]) -> list[dict[str, Any]]:
    issues = (result.get("verification") or {}).get("issues") or []
    return [issue for issue in issues if issue.get("severity") == "error"]


def _stored(repo: Path) -> dict[str, Any]:
    path = next((repo / "diagram-catalog" / "diagrams").rglob("ACT@*.puml"))
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---\n")[1])


def test_a_create_that_places_a_step_in_no_lane_is_refused_naming_the_step(repo: Path) -> None:
    result = _create(repo, {"swimlane": _LANES, "action": [{"id": "a1", "label": "Order"}]})

    assert result["wrote"] is False
    assert [(issue["code"], issue["details"]["subjects"]) for issue in _errors(result)] == [("E430", ["a1"])]


def test_a_dry_run_answers_the_same_refusal(repo: Path) -> None:
    result = _create(repo, {"swimlane": _LANES, "action": [{"id": "a1", "label": "Order"}]}, dry_run=True)

    assert result["wrote"] is False and [issue["code"] for issue in _errors(result)] == ["E430"]


def test_a_new_activity_diagram_starts_with_two_lanes_on_mcp(repo: Path) -> None:
    result = _create(repo, None)

    assert result["wrote"] is True, result
    assert [lane["label"] for lane in _stored(repo)["diagram-entities"]["swimlane"]] == ["Swimlane 1", "Swimlane 2"]


def test_a_stated_lane_is_not_seeded_over(repo: Path) -> None:
    result = _create(repo, {"swimlane": [_LANES[0]]})

    assert result["wrote"] is True, result
    assert [lane["id"] for lane in _stored(repo)["diagram-entities"]["swimlane"]] == ["you"]


def _with_a_stored_violation(repo: Path) -> Path:
    """A diagram whose stored content already places a step in no lane — written before the rule."""
    assert _create(repo, {"swimlane": _LANES, "action": [{"id": "a1", "label": "Order"}]},
                   [_in_lane("a1")])["wrote"] is True
    path = next((repo / "diagram-catalog" / "diagrams").rglob("ACT@*.puml"))
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("  - id: a1\n", "  - id: a1\n    label: Order\n  - id: loose\n", 1)
                    if "  - id: a1\n" in text else text, encoding="utf-8")
    assert "loose" in str(_stored(repo)["diagram-entities"]["action"])
    return path


def _edit(repo: Path, entities: dict[str, Any], connections: list[dict[str, Any]]) -> dict[str, Any]:
    return mcp.artifact_edit_diagram(
        artifact_id="ACT@1790000000.OrdrAb.ordering", diagram_entities=entities, diagram_connections=connections,
        dry_run=False, repo_root=str(repo),
    )


def test_an_edit_of_a_diagram_that_already_broke_a_rule_is_written(repo: Path) -> None:
    _with_a_stored_violation(repo)
    actions = [{"id": "a1", "label": "Order goods"}, {"id": "loose"}]

    result = _edit(repo, {"swimlane": _LANES, "action": actions}, [_in_lane("a1")])

    assert result["wrote"] is True, result


def test_an_edit_that_breaks_a_rule_anew_is_refused_naming_only_what_it_broke(repo: Path) -> None:
    _with_a_stored_violation(repo)
    actions = [{"id": "a1", "label": "Order"}, {"id": "loose"}, {"id": "a2", "label": "Ship"}]

    result = _edit(repo, {"swimlane": _LANES, "action": actions}, [_in_lane("a1")])

    assert result["wrote"] is False
    assert [(issue["code"], issue["details"]["subjects"]) for issue in _errors(result)] == [("E430", ["a2"])]
