"""A model-backed diagram's reference lists are what its projection draws, after a sync as at creation.

A diagram scoped by an entity is projected from the model: the scope decides what is drawn. Creating
one records what the projection drew. A sync re-projected the body and kept the stored lists whole,
adding to them and never taking away, so an entity the model had moved out of the scope stayed in
`entity-ids-used` on a picture that no longer drew it. Deleting that entity was then refused as still
referenced by the diagram, and stating the lists on a sync is refused for a model-backed diagram, so
no operation could correct it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_delete, artifact_bulk_write
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

_COMPOSITION = "archimate-composition"
_SERVING = "archimate-serving"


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


def _connect(repo: Path, source: str, connection_type: str, target: str) -> None:
    made = mcp.artifact_add_connection(
        source_entity=source, connection_type=connection_type, target_entity=target, dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made


def _disconnect(repo: Path, source: str, connection_type: str, target: str) -> None:
    removed = mcp.artifact_edit_connection(
        source_entity=source, connection_type=connection_type, target_entity=target, operation="remove",
        dry_run=False, repo_root=str(repo),
    )
    assert removed["wrote"], removed


class _Drawn:
    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.backend, self.pool, self.queue = (_component(repo, n) for n in ("Backend", "Pool", "Queue"))
        _connect(repo, self.backend, _COMPOSITION, self.pool)
        _connect(repo, self.backend, _COMPOSITION, self.queue)
        _connect(repo, self.pool, _SERVING, self.queue)
        made = mcp.artifact_create_diagram(
            diagram_type="c4-component", name="Backend components", diagram_entities={},
            bindings=[{
                "id": "bind-scope", "subject": {"kind": "diagram"}, "correspondence_kind": "scoped-by",
                "target": {"entity_id": self.backend},
            }],
            dry_run=False, repo_root=str(repo),
        )
        assert made["wrote"], made
        self.diagram = str(made["artifact_id"])
        self.path = repo / str(made["path"])

    def frontmatter(self) -> dict:
        return dict(parse_diagram_file(self.path).frontmatter)

    def body(self) -> str:
        return parse_diagram_file(self.path).puml_body

    def take_the_queue_out_of_the_scope(self) -> None:
        _disconnect(self.repo, self.pool, _SERVING, self.queue)
        _disconnect(self.repo, self.backend, _COMPOSITION, self.queue)

    def sync(self) -> dict:
        return mcp.artifact_edit_diagram(
            artifact_id=self.diagram, puml="auto-sync", dry_run=False, repo_root=str(self.repo),
        )


@pytest.fixture()
def drawn(repo: Path) -> _Drawn:
    return _Drawn(repo)


def test_creation_records_the_components_of_the_scope(drawn: _Drawn) -> None:
    """The fixture is what the tests below assume: the queue is drawn and recorded to begin with."""
    assert set(drawn.frontmatter()["entity-ids-used"]) == {drawn.backend, drawn.pool, drawn.queue}
    assert '"Queue"' in drawn.body()


def test_a_sync_stops_recording_an_entity_the_scope_no_longer_holds(drawn: _Drawn) -> None:
    """Deleting the relations takes them out of the diagram in the same write (B201); the element stays
    drawn, as an element that loses its last relation does, until a sync re-projects the scope."""
    drawn.take_the_queue_out_of_the_scope()
    assert not drawn.frontmatter().get("connection-ids-used")
    assert drawn.queue in drawn.frontmatter()["entity-ids-used"]

    synced = drawn.sync()

    assert synced["wrote"], synced
    assert synced["removed_entity_ids"] == [drawn.queue], synced
    assert synced["removed_connection_ids"] == [], synced
    assert '"Queue"' not in drawn.body()
    recorded = drawn.frontmatter()
    assert set(recorded["entity-ids-used"]) == {drawn.backend, drawn.pool}
    assert not recorded.get("connection-ids-used")


def test_the_entity_can_be_deleted_once_the_diagram_is_synced(drawn: _Drawn) -> None:
    """The reported symptom: refused as still referenced by a diagram that no longer drew it."""
    drawn.take_the_queue_out_of_the_scope()
    drawn.sync()

    deleted = mcp.artifact_delete_entity(artifact_id=drawn.queue, dry_run=False, repo_root=str(drawn.repo))

    assert deleted["wrote"], deleted


def test_a_batch_that_reconciles_the_diagram_leaves_it_recording_what_it_draws(drawn: _Drawn) -> None:
    """The same refresh, reached from a batch: the two transports must not differ in what they record."""
    _disconnect(drawn.repo, drawn.pool, _SERVING, drawn.queue)

    answer = artifact_bulk_delete(
        items=[
            {"op": "delete_connection", "source_entity": drawn.backend, "connection_type": _COMPOSITION,
             "target_entity": drawn.queue},
            {"op": "delete_entity", "artifact_id": drawn.queue},
        ],
        dry_run=False, auto_sync_diagrams=True, repo_root=str(drawn.repo),
    )

    assert [r.get("error") for r in answer["results"]] == [None, None], answer
    assert set(drawn.frontmatter()["entity-ids-used"]) == {drawn.backend, drawn.pool}
    assert '"Queue"' not in drawn.body()


@pytest.mark.parametrize("dry_run", [True, False])
def test_a_batch_removing_a_drawn_relation_answers_its_dry_run_as_its_write(drawn: _Drawn, dry_run: bool) -> None:
    """A batch's dry run is its write, made in its stage and published nowhere. Its reconcile was run as
    a dry run too, so it wrote nothing into the stage, and the verification that followed found the
    diagrams still recording the removed relation (E302): the preview refused what the write accepts."""
    answer = artifact_bulk_write(
        items=[{"op": "edit_connection", "operation": "remove", "source_entity": drawn.pool,
                "connection_type": _SERVING, "target_entity": drawn.queue}],
        dry_run=dry_run, auto_sync_diagrams=True, repo_root=str(drawn.repo),
    )

    assert answer["failed_count"] == 0, answer
    assert answer["batch_verification"]["valid"], answer["batch_verification"]
    assert answer["committed"] is not dry_run
