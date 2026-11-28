"""A batch write changes only content its writer may write, whatever its items name. [4.6]

The repository has two groups of entities, `open` and `closed`. The writer's scope admits `open`. Through
the real batch write path, which stages every item and publishes the set as one transaction:

* a batch inside `open` is made;
* a batch creating content in `closed` is refused;
* a delete of an entity in `open` that an entity in `closed` relates to must first remove that relation,
  which is stored beside its source — in `closed`. The batch that does both is refused with the code
  `outside_your_scope`, and nothing of it is made: the entity is still there, and so is the relation.

The same batches are made by a writer of everything, so the refusals are the scope's and not the fixture's.

Single writes are put on the same path one kind at a time
(tests/tools/test_a_single_write_publishes_through_a_transaction.py). Until all are, a role confined to a
space is not let through to writes at all
(tests/architecture/test_a_role_in_a_space_reaches_only_what_is_selected_by_row.py).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.application.artifacts.visibility import Readable, VisibilityScope, writing_with
from src.application.artifacts.write_effects import OUTSIDE_YOUR_SCOPE, OutsideYourScope, outside
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_delete, artifact_bulk_write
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


def _relate(repo: Path, source: str, target: str) -> None:
    made = mcp.artifact_add_connection(
        source_entity=source, connection_type=INFLUENCE, target_entity=target, dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made


def _state(repo: Path) -> dict[str, str]:
    return {
        str(path.relative_to(repo)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(repo.rglob("*.md"))
    }


def _create(name: str, group: str) -> dict[str, object]:
    return {"op": "create_entity", "artifact_type": "value", "name": name, "group": group}


def _delete_with_its_relation(repo: Path, source: str, target: str) -> dict[str, object]:
    return artifact_bulk_delete(
        items=[
            {"op": "delete_connection", "source_entity": source, "connection_type": INFLUENCE,
             "target_entity": target},
            {"op": "delete_entity", "artifact_id": target},
        ],
        dry_run=False, repo_root=str(repo),
    )


class TestAWriterOfOneSpace:
    def test_makes_a_batch_inside_it(self, repo: Path) -> None:
        with writing_with(lambda: OF_OPEN):
            made = artifact_bulk_write(items=[_create("Mine", "open")], dry_run=False, repo_root=str(repo))

        assert list((repo / "projects" / "open").rglob("*.mine.md")), made

    def test_is_refused_a_batch_creating_content_outside_it(self, repo: Path) -> None:
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope) as refused:
            artifact_bulk_write(
                items=[_create("Mine", "open"), _create("Planted", "closed")], dry_run=False, repo_root=str(repo),
            )

        assert refused.value.code == OUTSIDE_YOUR_SCOPE == "outside_your_scope"
        assert _state(repo) == before, "the item inside the scope was not made either"

    def test_is_refused_a_delete_whose_effects_reach_outside_it_and_nothing_is_made(self, repo: Path) -> None:
        """The cascading delete: the relation into the deleted entity is stored beside its source."""
        mine, theirs = _entity(repo, "Mine", "open"), _entity(repo, "Theirs", "closed")
        _relate(repo, theirs, mine)
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope) as refused:
            _delete_with_its_relation(repo, theirs, mine)

        assert "1 file" in str(refused.value) and "closed" not in str(refused.value), "it counts, and names nothing"
        assert _state(repo) == before
        assert not list((repo / ".arch-repo").rglob("intent")), "no transaction was left to recover"

    def test_the_same_delete_is_made_by_a_writer_of_everything(self, repo: Path) -> None:
        mine, theirs = _entity(repo, "Mine", "open"), _entity(repo, "Theirs", "closed")
        _relate(repo, theirs, mine)

        deleted = _delete_with_its_relation(repo, theirs, mine)

        assert [item["wrote"] for item in deleted["results"]] == [True, True], deleted  # type: ignore[index, union-attr]
        assert not list(repo.rglob("*.mine.md"))


class TestWhatAScopeAdmitsAWriteTo:
    def test_an_artifact_by_its_kind_and_group(self, repo: Path) -> None:
        inside = "projects/open/model/motivation/value/VAL@1.a.x.md"
        beside = "projects/open/model/motivation/value/VAL@1.a.x.outgoing.md"
        other = "projects/closed/model/motivation/value/VAL@1.b.y.md"
        nowhere = "model/motivation/value/VAL@1.c.z.md"

        assert outside(OF_OPEN, "engagement", repo, [inside, beside, other, nowhere]) == [other, nowhere]

    def test_nothing_in_a_repository_of_another_tier(self, repo: Path) -> None:
        inside = "projects/open/model/motivation/value/VAL@1.a.x.md"

        assert outside(OF_OPEN, "enterprise", repo, [inside]) == [inside]
        assert outside(OF_OPEN, "unknown", repo, [inside]) == [inside]

    def test_what_is_neither_an_artifact_nor_generated_from_one_is_not_a_restricted_writers(self, repo: Path) -> None:
        assert outside(OF_OPEN, "engagement", repo, [".arch-repo/groups.yaml"]) == [".arch-repo/groups.yaml"]
