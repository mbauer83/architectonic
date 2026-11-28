"""A write of one artifact publishes through the staged transaction, so its effects are judged before any
of them is there. [4.6, I-20]

The repository has two groups of entities, `open` and `closed`; the writer's scope admits `open`. A
relation is stored beside its source. So adding, changing or removing a relation whose source is in
`closed` changes a file in `closed`, whichever entity the request was thought to be about — and a writer
of `open` is refused it, with the live repository byte for byte as it was. Before, such a write went
straight to the file: nothing judged it, and the answer was `wrote: true`.

The same writes are made by a writer of everything, so the refusals are the scope's.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.application.artifacts.visibility import Readable, VisibilityScope, writing_with
from src.application.artifacts.write_effects import OutsideYourScope
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.write.group import artifact_group
from src.infrastructure.workspace.engagement_repo_template import ensure_arch_repo_defaults

_KINDS = ("entity", "connection", "diagram", "document")
INFLUENCE = "archimate-influence"
OF_OPEN = VisibilityScope.of(Readable("engagement", kind, frozenset({"open"})) for kind in _KINDS)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    ensure_arch_repo_defaults(root)
    for slug in ("open", "closed"):
        made = artifact_group(
            kind="model-project", action="create", target=slug, name=slug.title(), dry_run=False,
            repo_root=str(root),
        )
        assert made.get("wrote", True), made
    return root


def _entity(repo: Path, name: str, group: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="value", name=name, group=group, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _relate(repo: Path, source: str, target: str, *, dry_run: bool = False) -> dict[str, object]:
    return mcp.artifact_add_connection(
        source_entity=source, connection_type=INFLUENCE, target_entity=target, dry_run=dry_run,
        repo_root=str(repo),
    )


def _state(repo: Path) -> dict[str, str]:
    return {
        str(path.relative_to(repo)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(repo.rglob("*.md"))
    }


def _transactions_left(repo: Path) -> list[Path]:
    root = repo / ".arch-repo" / "transactions"
    return sorted(root.iterdir()) if root.is_dir() else []


@pytest.fixture()
def pair(repo: Path) -> tuple[str, str]:
    """An entity the writer may write, and one they may not."""
    return _entity(repo, "Mine", "open"), _entity(repo, "Theirs", "closed")


class TestAWriterOfOneSpace:
    def test_adds_a_relation_stored_beside_their_own_entity(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair

        with writing_with(lambda: OF_OPEN):
            made = _relate(repo, mine, theirs)

        assert made["wrote"], made
        assert str(made["path"]).startswith(str(repo / "projects" / "open")), "the answer names the live file"
        assert Path(str(made["path"])).is_file()
        assert _transactions_left(repo) == []

    def test_is_refused_a_relation_stored_beside_an_entity_outside_it(
        self, repo: Path, pair: tuple[str, str],
    ) -> None:
        mine, theirs = pair
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope) as refused:
            _relate(repo, theirs, mine)

        assert "closed" not in str(refused.value), "it counts, and names nothing"
        assert _state(repo) == before
        assert _transactions_left(repo) == [], "no transaction was left to recover"

    def test_is_refused_changing_and_removing_one_stored_there(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair
        assert _relate(repo, theirs, mine)["wrote"]
        before = _state(repo)

        for operation, more in (("update", {"description": "rewritten"}), ("remove", {})):
            with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
                mcp.artifact_edit_connection(
                    source_entity=theirs, target_entity=mine, connection_type=INFLUENCE, operation=operation,
                    dry_run=False, repo_root=str(repo), **more,
                )

        assert _state(repo) == before

    def test_a_dry_run_stages_nothing_and_writes_nothing(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair
        before = _state(repo)

        with writing_with(lambda: OF_OPEN):
            previewed = _relate(repo, mine, theirs, dry_run=True)

        assert previewed["wrote"] is False and _state(repo) == before
        assert _transactions_left(repo) == []


class TestAWriterOfEverything:
    def test_makes_changes_and_removes_the_same_relation(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair

        made = _relate(repo, theirs, mine)
        changed = mcp.artifact_edit_connection(
            source_entity=theirs, target_entity=mine, connection_type=INFLUENCE, description="rewritten",
            dry_run=False, repo_root=str(repo),
        )

        assert made["wrote"] and changed["wrote"], (made, changed)
        outgoing = Path(str(made["path"]))
        assert outgoing.is_relative_to(repo / "projects" / "closed") and "rewritten" in outgoing.read_text()

        removed = mcp.artifact_edit_connection(
            source_entity=theirs, target_entity=mine, connection_type=INFLUENCE, operation="remove",
            dry_run=False, repo_root=str(repo),
        )

        assert removed["wrote"], removed
        assert not outgoing.exists(), "a relations file left empty is removed"
        assert _transactions_left(repo) == []

    def test_a_write_the_operation_refuses_leaves_no_transaction_behind(
        self, repo: Path, pair: tuple[str, str],
    ) -> None:
        mine, _ = pair
        before = _state(repo)

        with pytest.raises(ValueError, match="not found in model"):
            mcp.artifact_add_connection(
                source_entity=mine, connection_type=INFLUENCE, target_entity="VAL@0.nothing.there", dry_run=False,
                repo_root=str(repo),
            )

        assert _state(repo) == before and _transactions_left(repo) == []
