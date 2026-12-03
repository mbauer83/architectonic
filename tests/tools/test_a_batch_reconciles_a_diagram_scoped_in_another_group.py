"""A batch reconciles a model-backed diagram whose scope lies in a group the batch did not write.

A batch's first write builds the index of its stage, and the index reads which model roots a
repository has off its directories. A stage holds only the directories something has written into, so
that index held the first write's group alone. Reconciling a diagram scoped by an entity of another
group then failed on a scope entity that exists: `'c4-component': scope entity '…' not found`, raised
out of the whole call, so the batch answered nothing.

It needs two groups to show. With one, or with the scope in the group written first, the index happens
to hold what the diagram is projected from.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_delete
from src.infrastructure.mcp.artifact_mcp.write.group import artifact_group
from src.infrastructure.write.artifact_write.batch_transaction import create_staging_repo

_SERVING = "archimate-serving"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    for slug in ("platform", "store"):
        made = artifact_group(
            kind="model-project", action="create", target=slug, name=slug.title(), dry_run=False,
            repo_root=str(root),
        )
        assert made["wrote"], made
    return root


def _component(repo: Path, name: str, group: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, group=group, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _connect(repo: Path, source: str, connection_type: str, target: str) -> None:
    made = mcp.artifact_add_connection(
        source_entity=source, connection_type=connection_type, target_entity=target, dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made


@pytest.fixture()
def drawn(repo: Path) -> tuple[str, str, str, str]:
    """A backend in one group composed of a pool and a queue in another, and its component diagram."""
    backend = _component(repo, "Backend", "platform")
    pool, queue = _component(repo, "Pool", "store"), _component(repo, "Queue", "store")
    _connect(repo, backend, "archimate-composition", pool)
    _connect(repo, backend, "archimate-composition", queue)
    _connect(repo, pool, _SERVING, queue)
    diagram = mcp.artifact_create_diagram(
        diagram_type="c4-component", name="Backend components", diagram_entities={},
        bindings=[{
            "id": "bind-scope", "subject": {"kind": "diagram"}, "correspondence_kind": "scoped-by",
            "target": {"entity_id": backend},
        }],
        dry_run=False, repo_root=str(repo),
    )
    assert diagram["wrote"], diagram
    return backend, pool, queue, str(diagram["artifact_id"])


def test_a_delete_in_one_group_reconciles_a_diagram_scoped_in_another(
    repo: Path, drawn: tuple[str, str, str, str],
) -> None:
    _backend, pool, queue, diagram = drawn

    answer = artifact_bulk_delete(
        items=[{"op": "delete_connection", "source_entity": pool, "connection_type": _SERVING,
                "target_entity": queue}],
        dry_run=False, auto_sync_diagrams=True, repo_root=str(repo),
    )

    assert answer["batch_verification"]["valid"], answer
    assert [r["wrote"] for r in answer["results"]] == [True], answer
    assert [a["artifact_id"] for a in answer["batch_verification"]["auto_synced_diagrams"]] == [diagram]


def test_the_index_of_a_stage_holds_the_groups_the_stage_has_not_written(
    repo: Path, drawn: tuple[str, str, str, str],
) -> None:
    """The mechanism: an index asked for once one group's file is in the stage holds the others too."""
    backend, pool, queue, _diagram = drawn
    staging, staged = create_staging_repo(repo)
    try:
        written = next((repo / "projects" / "store").rglob("*.outgoing.md"))
        in_stage = staged / written.relative_to(repo)
        in_stage.parent.mkdir(parents=True)
        in_stage.write_text(written.read_text(encoding="utf-8"), encoding="utf-8")

        index = shared_artifact_index([staged])

        assert {backend, pool, queue} <= index.entity_ids()
    finally:
        staging.cleanup()
