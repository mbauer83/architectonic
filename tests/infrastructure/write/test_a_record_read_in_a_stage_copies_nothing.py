"""A record read through a write's stage names where its file stands there, and copies nothing in.

Every diagram save verified its picture by asking the stage for every element's record, to learn the
alias each states — and each lookup copied the element's file and its outgoing file into the stage:
~1,100 files on the self-model, ~1.1 s of every save, read by nobody. A record is what was parsed from
the file; only a caller that opens or changes the file needs it there, and it locates the file first.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk.staged_state import StagedStore, staged_store
from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write
from src.infrastructure.write.artifact_write.batch_transaction import create_staging_repo


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, name: str) -> dict[str, object]:
    created = mcp.artifact_create_entity(artifact_type="requirement", name=name, dry_run=False, repo_root=str(repo))
    assert created["wrote"], created
    return created


def _connected(repo: Path) -> tuple[dict[str, object], dict[str, object], str]:
    source, target = _entity(repo, "Source"), _entity(repo, "Target")
    added = mcp.artifact_add_connection(
        source_entity=str(source["artifact_id"]), connection_type="archimate-association",
        target_entity=str(target["artifact_id"]), dry_run=False, repo_root=str(repo),
    )
    assert added["wrote"], added
    return source, target, str(added["artifact_id"])


@pytest.fixture()
def stage(repo: Path) -> Iterator[tuple[Path, StagedStore]]:
    staging, staged_root = create_staging_repo(repo)
    try:
        yield staged_root, staged_store(live_root=repo, staged_root=staged_root, touched_paths=set())
    finally:
        staging.cleanup()


def _model_files(staged_root: Path) -> list[Path]:
    return sorted(path for path in (staged_root / "model").rglob("*") if path.is_file()) if (
        staged_root / "model").is_dir() else []


def test_reading_records_through_a_stage_copies_no_file_into_it(
    repo: Path, stage: tuple[Path, StagedStore],
) -> None:
    source, target, connection = _connected(repo)
    staged_root, store = stage

    entity = store.get_entity(str(source["artifact_id"]))
    listed = store.list_entities()
    relation = store.get_connection(connection)
    attached = store.find_connections_for(str(target["artifact_id"]))

    assert entity is not None and relation is not None and attached
    assert entity.path == staged_root / str(source["path"]), "a record names where its file stands in the stage"
    assert {one.artifact_id for one in listed} >= {source["artifact_id"], target["artifact_id"]}
    assert _model_files(staged_root) == [], "reading records brought files into the stage"


def test_locating_a_file_to_open_brings_it_in(repo: Path, stage: tuple[Path, StagedStore]) -> None:
    source, _, _ = _connected(repo)
    staged_root, store = stage

    located = store.find_file_by_id(str(source["artifact_id"]))

    assert located == staged_root / str(source["path"])
    assert located.read_text(encoding="utf-8") == (repo / str(source["path"])).read_text(encoding="utf-8")
    assert located.with_suffix(".outgoing.md").is_file(), "an entity's outgoing file comes in with it"


def test_a_batch_that_reads_an_element_and_then_changes_it_publishes_both(repo: Path) -> None:
    """Regression guard: a record read no longer brings the file in, so the write that follows in the same
    transaction must still find, change and publish it — and keep what the read was for."""
    source, target = _entity(repo, "Source"), _entity(repo, "Target")
    source_id, target_id = str(source["artifact_id"]), str(target["artifact_id"])

    answer = artifact_bulk_write(dry_run=False, repo_root=str(repo), items=[
        {"op": "add_connection", "source_entity": source_id, "connection_type": "archimate-association",
         "target_entity": target_id},
        {"op": "edit_entity", "artifact_id": source_id, "summary": "Changed after it was read."},
        {"op": "add_connection", "source_entity": target_id, "connection_type": "archimate-association",
         "target_entity": source_id},
        {"op": "edit_entity", "artifact_id": target_id, "summary": "Changed as well."},
    ])

    assert answer.get("committed") is True, answer
    source_file, target_file = repo / str(source["path"]), repo / str(target["path"])
    assert "Changed after it was read." in source_file.read_text(encoding="utf-8")
    assert target_id in source_file.with_suffix(".outgoing.md").read_text(encoding="utf-8")
    assert "Changed as well." in target_file.read_text(encoding="utf-8")
    assert source_id in target_file.with_suffix(".outgoing.md").read_text(encoding="utf-8")
    assert not any((repo / ".arch-repo" / "transactions").glob("*/staged")), "a stage was left behind"
