"""A batch asks its own stage whether an id is taken, and indexes none to learn it.

A create in a batch or a canvas save asked whether its random part was taken of an index of the stage,
built by scanning the whole repository again (about 0.9 s on the self-model); and the batch kept that
index current from its first write on, so it was built even where nothing asked. The stage's own store
— the live index with what the batch staged over it — holds the answer already. What the question
guards stays guarded: an id the live repository holds, and one an earlier item of the same batch took.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.artifact_index import held_artifact_index, mutable_artifact_index, service
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write
from src.infrastructure.write.artifact_write._artifact_deduplication import extract_random_part
from src.infrastructure.write.artifact_write.staged_state import this_repository_as_staged

TRANSACTIONS = "/.arch-repo/transactions/"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    (root / ".arch-repo" / "documents").mkdir(parents=True)
    (root / ".arch-repo" / "documents" / "adr.json").write_text(
        '{"abbreviation": "ADR", "name": "Decision", "required_sections": ["Context"]}', encoding="utf-8")
    return root


@pytest.fixture()
def stages_indexed(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    built: list[list[str]] = []
    init = service.ArtifactIndex.__init__

    def recorded(self: service.ArtifactIndex, *args: object, **kwargs: object) -> None:
        init(self, *args, **kwargs)  # type: ignore[arg-type]
        roots = [str(mount.root) for mount in self.repo_mounts]
        if any(TRANSACTIONS in root for root in roots):
            built.append(roots)

    monkeypatch.setattr(service.ArtifactIndex, "__init__", recorded)
    return built


def _value(repo: Path, name: str) -> dict[str, object]:
    created = mcp.artifact_create_entity(artifact_type="value", name=name, dry_run=False, repo_root=str(repo))
    assert created["wrote"], created
    return created


def _created(answer: dict[str, object]) -> list[str]:
    assert answer.get("committed") is True, answer
    return [str(item["artifact_id"]) for item in answer["items"]]  # type: ignore[index, union-attr]


def test_a_batch_of_creates_indexes_no_stage(repo: Path, stages_indexed: list[list[str]]) -> None:
    _value(repo, "Held")  # the live index is built, and is not what is counted
    stages_indexed.clear()

    _created(artifact_bulk_write(dry_run=False, repo_root=str(repo), detail="full", items=[
        {"op": "create_entity", "artifact_type": "value", "name": f"Made {number}"} for number in range(3)]))

    assert stages_indexed == [], f"the batch indexed its stage: {stages_indexed}"


def test_two_creates_of_one_batch_asking_for_one_random_part_are_told_apart(
    repo: Path, stages_indexed: list[list[str]],
) -> None:
    _value(repo, "Held")
    asked = "VAL@1790000000.Clash01.first"

    first, second = _created(artifact_bulk_write(dry_run=False, repo_root=str(repo), detail="full", items=[
        {"op": "create_entity", "artifact_type": "value", "name": "First", "artifact_id": asked},
        {"op": "create_entity", "artifact_type": "value", "name": "Second",
         "artifact_id": "VAL@1790000000.Clash01.second"},
    ]))

    assert first == asked
    assert extract_random_part(second) != extract_random_part(first), (first, second)
    assert stages_indexed == []


def test_a_random_part_the_live_repository_holds_is_not_taken_again(repo: Path) -> None:
    held = str(_value(repo, "Held")["artifact_id"])
    asked = f"VAL@1790000000.{extract_random_part(held)}.another"

    (made,) = _created(artifact_bulk_write(dry_run=False, repo_root=str(repo), detail="full", items=[
        {"op": "create_entity", "artifact_type": "value", "name": "Another", "artifact_id": asked}]))

    assert extract_random_part(made) != extract_random_part(held), (held, made)


def test_outside_a_write_no_stage_is_read_through(repo: Path) -> None:
    assert this_repository_as_staged(repo) is None


def test_a_batch_edits_a_document_linking_to_an_element_it_left_alone(repo: Path) -> None:
    """Regression: the stage holds what the batch touched, so a document verified there linked to nothing
    for every element the batch did not touch, and its edit was refused — whatever else the batch held."""
    element = _value(repo, "Linked")
    document = mcp.artifact_create_document(
        doc_type="adr", title="Decided", body=f"## Context\n\nSee [it]({element['artifact_id']}).\n",
        dry_run=False, repo_root=str(repo),
    )
    assert document["wrote"], document

    answer = artifact_bulk_write(dry_run=False, repo_root=str(repo), detail="full", items=[
        {"op": "edit_document", "artifact_id": document["artifact_id"], "keywords": ["kept"]}])

    assert answer.get("committed") is True, answer
    assert "kept" in (repo / str(document["path"])).read_text(encoding="utf-8")


def test_the_held_index_of_a_root_is_answered_and_none_is_built_for_asking(tmp_path: Path) -> None:
    never_indexed = tmp_path / "engagements" / "ENG-U" / "architecture-repository"
    (never_indexed / "model").mkdir(parents=True)

    assert held_artifact_index(never_indexed) is None
    assert held_artifact_index(never_indexed) is None, "asking built one"
    built = mutable_artifact_index(never_indexed)
    assert held_artifact_index(never_indexed) is built
