"""A diagram reconciled after one of its relations is deleted records none in its place.

The reconcile resolves each recorded relation and, failing that, follows a rename by the rename-stable
part of the id. It took that part with the entity reading (`stable_id`), which cuts a relation id after
its target's random part — dropping the target's slug, and the type with it. Two relations from one
element to two elements created in the same second then share it: deleting one, every diagram drawing
it was "reconciled" to record the other, though it drew neither of the other's ends. Found from the
canvas, where Save deleted a relation and the other diagram drawing it went on recording one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

SERVING = "archimate-serving"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _element(repo: Path, name: str, random: str) -> str:
    """An element made in the same second as the others: its id states the moment, as one made in a batch."""
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, artifact_id=f"APP@1790000000.{random}.{name.lower()}",
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _relate(repo: Path, source: str, target: str) -> None:
    made = mcp.artifact_add_connection(
        source_entity=source, connection_type=SERVING, target_entity=target, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made


def _diagram(repo: Path, name: str, members: list[str]) -> Path:
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name=name, entity_ids=members, connection_inference="auto",
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return repo / str(made["path"])


def test_the_other_relation_from_the_same_element_is_not_recorded_in_its_place(repo: Path) -> None:
    named = (("Portal", "PrtlAb1"), ("Billing", "BllnAb2"), ("Ledger", "LdgrAb3"))
    portal, billing, ledger = (_element(repo, name, random) for name, random in named)
    _relate(repo, portal, billing)
    _relate(repo, portal, ledger)
    _diagram(repo, "Everything", [portal, billing, ledger])
    pair = _diagram(repo, "Portal and billing", [portal, billing])
    assert len(parse_diagram_file(pair).frontmatter.get("connection-ids-used") or []) == 1

    removed = mcp.artifact_edit_connection(
        source_entity=portal, target_entity=billing, connection_type=SERVING, operation="remove",
        dry_run=False, repo_root=str(repo),
    )

    assert removed["wrote"], removed
    recorded = parse_diagram_file(pair).frontmatter
    assert not recorded.get("connection-ids-used"), recorded.get("connection-ids-used")
    assert len(recorded["entity-ids-used"]) == 2
