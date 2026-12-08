"""A batch that reconciles diagrams verifies every one of them, written or not, before it commits.

`artifact_bulk_delete(auto_sync_diagrams=true)` deletes an element and reconciles each diagram that drew
it. A hand-laid diagram (`manual-layout`) keeps its body verbatim through a sync, so where its body draws
the element the sync cannot take it out, writes nothing — and the batch verified only the files it had
written. It answered `valid: true`, committed the deletion, and left the diagram naming an element and
relations that no longer existed: an entity, three connections and three drawn arrows the verifier
reported as errors (E301, E302, E317) on the next full pass. Met deleting a role from a copy of the
self-model.

The batch now verifies each diagram it reconciled as well as each file it wrote, so a diagram the sync
could not bring into line refuses the batch and nothing is committed. A diagram the sync does bring into
line is unaffected.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write

_SERVING = "archimate-serving"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _drawn(repo: Path, *, hand_laid: bool) -> tuple[str, str, Path]:
    """Two components, one serving the other, drawn on a diagram; laid out by hand if *hand_laid*."""
    provider, consumer = (
        str(mcp.artifact_create_entity(
            artifact_type="application-component", name=name, dry_run=False, repo_root=str(repo),
        )["artifact_id"])
        for name in ("Provider", "Consumer")
    )
    assert mcp.artifact_add_connection(
        source_entity=provider, connection_type=_SERVING, target_entity=consumer, dry_run=False, repo_root=str(repo),
    )["wrote"]
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Serving", entity_ids=[provider, consumer], dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made
    diagram = str(made["artifact_id"])
    if hand_laid:
        laid = mcp.artifact_edit_diagram(artifact_id=diagram, manual_layout=True, dry_run=False, repo_root=str(repo))
        assert laid["wrote"], laid
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{diagram}.puml"))
    return provider, consumer, path


def _digest(repo: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in repo.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(repo)).encode() + path.read_bytes())
    return digest.hexdigest()


def _delete(repo: Path, artifact_id: str) -> dict[str, object]:
    return mcp.artifact_bulk_delete(
        items=[{"op": "delete_entity", "artifact_id": artifact_id}], auto_sync_diagrams=True, dry_run=False,
        repo_root=str(repo),
    )


def test_a_hand_laid_diagram_the_sync_cannot_reconcile_refuses_the_batch(repo: Path) -> None:
    provider, _consumer, diagram = _drawn(repo, hand_laid=True)
    before = _digest(repo)

    answer = _delete(repo, provider)

    verification = answer["batch_verification"]
    assert isinstance(verification, dict) and verification["valid"] is False, answer
    assert any(diagram.stem in str(result) for result in verification["results"]), verification
    assert _digest(repo) == before


def test_a_diagram_the_sync_reconciles_lets_the_batch_commit(repo: Path) -> None:
    provider, _consumer, diagram = _drawn(repo, hand_laid=False)

    answer = _delete(repo, provider)

    verification = answer["batch_verification"]
    assert isinstance(verification, dict) and verification["valid"] is True, answer
    recorded = parse_frontmatter(diagram.read_text(encoding="utf-8"))["entity-ids-used"]
    assert all(not str(item).startswith(provider.rsplit(".", 1)[0]) for item in recorded)


def _remove_relation(repo: Path, provider: str, consumer: str) -> dict[str, object]:
    return artifact_bulk_write(
        items=[{"op": "edit_connection", "source_entity": provider, "connection_type": _SERVING,
                "target_entity": consumer, "operation": "remove"}],
        auto_sync_diagrams=True, dry_run=False, repo_root=str(repo),
    )


def test_the_bulk_write_verifies_a_hand_laid_diagram_it_could_not_reconcile(repo: Path) -> None:
    """The same gap on the bulk write: a relation removed under a hand-laid arrow that still draws it."""
    provider, consumer, diagram = _drawn(repo, hand_laid=True)
    before = _digest(repo)

    answer = _remove_relation(repo, provider, consumer)

    assert answer.get("committed") is not True, answer
    assert diagram.stem in str(answer), answer
    assert _digest(repo) == before
