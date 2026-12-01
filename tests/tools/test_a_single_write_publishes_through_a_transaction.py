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

from src.application import rename_followers
from src.application.artifacts.visibility import Readable, VisibilityScope, reading_with, writing_with
from src.application.artifacts.write_effects import OutsideYourScope
from src.application.rename_followers import ArtifactRenamed
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.delete_tools import artifact_delete_diagram
from src.infrastructure.mcp.artifact_mcp.write.document import artifact_delete_document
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
        assert str(made["path"]).startswith("projects/open/"), "the answer names the live file"
        assert (repo / str(made["path"])).is_file()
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
        outgoing = repo / str(made["path"])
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


def _entity_file(repo: Path, artifact_id: str) -> Path:
    [found] = [path for path in repo.rglob("*.md") if path.name.startswith(artifact_id.rsplit(".", 1)[0])
               and not path.name.endswith(".outgoing.md")]
    return found


class TestEntitiesForAWriterOfOneSpace:
    def test_creates_edits_and_deletes_their_own(self, repo: Path) -> None:
        with writing_with(lambda: OF_OPEN):
            mine = _entity(repo, "Mine", "open")
            edited = mcp.artifact_edit_entity(artifact_id=mine, summary="Mine, described", dry_run=False,
                                              repo_root=str(repo))
            assert edited["wrote"], edited
            assert "Mine, described" in _entity_file(repo, mine).read_text()
            deleted = mcp.artifact_delete_entity(artifact_id=mine, dry_run=False, repo_root=str(repo))

        assert deleted["wrote"], deleted
        assert not list((repo / "projects" / "open").rglob("*.mine.md"))
        assert _transactions_left(repo) == []

    def test_is_refused_creating_one_outside_it(self, repo: Path) -> None:
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_create_entity(
                artifact_type="value", name="Planted", group="closed", dry_run=False, repo_root=str(repo),
            )

        assert _state(repo) == before and _transactions_left(repo) == []

    def test_is_refused_editing_and_deleting_one_outside_it(self, repo: Path, pair: tuple[str, str]) -> None:
        _, theirs = pair
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_edit_entity(artifact_id=theirs, summary="defaced", dry_run=False, repo_root=str(repo))
        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_delete_entity(artifact_id=theirs, dry_run=False, repo_root=str(repo))

        assert _state(repo) == before and _transactions_left(repo) == []

    def test_is_refused_moving_their_own_into_a_group_outside_it(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, _ = pair
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_edit_entity(artifact_id=mine, group="closed", dry_run=False, repo_root=str(repo))

        assert _state(repo) == before, "arriving in a group is a write there"

    def test_renames_their_own_and_what_names_it_elsewhere_follows(
        self, repo: Path, pair: tuple[str, str],
    ) -> None:
        """A relation from another group's entity names this one. Renaming this one rewrites that relation,
        in a file the writer may not write — to keep it naming the same entity, which is maintenance and
        not the writer's change. Refusing it would make an entity unrenameable by its own editors as soon
        as anyone elsewhere related to it."""
        mine, theirs = pair
        relation = repo / str(_relate(repo, theirs, mine)["path"])
        assert relation.is_relative_to(repo / "projects" / "closed")
        theirs_file = _entity_file(repo, theirs)
        theirs_before = theirs_file.read_bytes()

        with writing_with(lambda: OF_OPEN):
            renamed = mcp.artifact_edit_entity(
                artifact_id=mine, name="Mine renamed", dry_run=False, repo_root=str(repo),
            )

        assert renamed["wrote"], renamed
        new_id = str(renamed["artifact_id"])
        named = relation.read_text().splitlines()
        assert new_id != mine and f"### {INFLUENCE} → {new_id}" in named and f"### {INFLUENCE} → {mine}" not in named
        assert theirs_file.read_bytes() == theirs_before, "only what named the renamed entity was rewritten"
        assert _transactions_left(repo) == []

    def test_renames_their_own_with_the_relations_it_states(self, repo: Path, pair: tuple[str, str]) -> None:
        """An entity that states relations is renamed with its relations file, in a transaction of its
        own inside the write's stage. That inner one is the write's, and the write is judged whole."""
        mine, theirs = pair
        own = repo / str(_relate(repo, mine, theirs)["path"])
        assert _relate(repo, theirs, mine)["wrote"]

        with writing_with(lambda: OF_OPEN):
            renamed = mcp.artifact_edit_entity(
                artifact_id=mine, name="Mine renamed", dry_run=False, repo_root=str(repo),
            )

        assert renamed["wrote"], renamed
        new_id = str(renamed["artifact_id"])
        moved = own.with_name(f"{new_id}.outgoing.md")
        assert moved.is_file() and not own.exists()
        assert f"source-entity: {new_id}" in moved.read_text()
        assert _transactions_left(repo) == []

    def test_is_still_refused_a_rename_that_also_moves_the_entity_outside_it(
        self, repo: Path, pair: tuple[str, str],
    ) -> None:
        """Maintenance is let through; the writer's own change is not. Arriving in another group is one."""
        mine, theirs = pair
        assert _relate(repo, theirs, mine)["wrote"]
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_edit_entity(
                artifact_id=mine, name="Mine renamed", group="closed", dry_run=False, repo_root=str(repo),
            )

        assert _state(repo) == before and _transactions_left(repo) == []


class TestARenameIsAnnouncedOnceItIsPublished:
    def test_the_other_tiers_hear_of_it_after_the_files_are_there_and_never_of_a_refused_one(
        self, repo: Path, pair: tuple[str, str], monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        mine, theirs = pair
        assert _relate(repo, theirs, mine)["wrote"]
        heard: list[tuple[str, bool]] = []

        def follower(rename: ArtifactRenamed) -> tuple[str, ...]:
            if rename.old_artifact_id == mine:
                published = bool(list(repo.rglob(f"{rename.new_artifact_id}.md")))
                heard.append((rename.new_artifact_id, published))
            return ()

        monkeypatch.setattr(rename_followers, "_FOLLOWERS", [*rename_followers.registered_rename_followers(), follower])

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_edit_entity(
                artifact_id=mine, name="Mine renamed", group="closed", dry_run=False, repo_root=str(repo),
            )
        assert heard == [], "a rename that was refused changed nothing, so nobody is told"

        renamed = mcp.artifact_edit_entity(artifact_id=mine, name="Mine renamed", dry_run=False, repo_root=str(repo))

        assert renamed["wrote"], renamed
        assert [published for _, published in heard] == [True], "told once, with the renamed file in place"


class TestNothingOfATransactionOutlivesIt:
    """An operation in a stage may ask for an index of its staged root. The cache of shared indexes is
    for the life of the process, so each one left there is kept for good."""

    @staticmethod
    def _indexes_of_stages() -> list[str]:
        from src.infrastructure.artifact_index import bootstrap  # noqa: PLC0415

        return [key for key in (*bootstrap._services, *bootstrap._combined_views) if "transactions" in key]

    def test_a_single_write_leaves_no_index_of_its_staging_tree(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair
        for number in range(3):
            _entity(repo, f"Another {number}", "open")
        assert _relate(repo, mine, theirs)["wrote"]

        assert self._indexes_of_stages() == []

    def test_a_refused_write_leaves_none_either(self, repo: Path) -> None:
        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_create_entity(
                artifact_type="value", name="Planted", group="closed", dry_run=False, repo_root=str(repo),
            )

        assert self._indexes_of_stages() == []

    def test_a_batch_leaves_none(self, repo: Path) -> None:
        from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_write  # noqa: PLC0415

        made = artifact_bulk_write(
            items=[{"op": "create_entity", "artifact_type": "value", "name": "Batched", "group": "open"}],
            dry_run=False, repo_root=str(repo),
        )

        assert list((repo / "projects" / "open").rglob("*.batched.md")), made
        assert self._indexes_of_stages() == []


class TestAWholeEngagementOperation:
    def test_writes_its_artifacts_in_place_and_opens_no_transaction(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from src.infrastructure.write.artifact_write import single_write  # noqa: PLC0415

        def no_stage(*_: object, **__: object) -> None:
            raise AssertionError("a transaction was opened for one artifact of a whole-engagement write")

        monkeypatch.setattr(single_write, "create_staging_repo", no_stage)

        with single_write.written_in_place():
            first, second = _entity(repo, "Imported one", "open"), _entity(repo, "Imported two", "open")
            assert _relate(repo, first, second)["wrote"]

        assert len(list((repo / "projects" / "open").rglob("*.imported-*.md"))) == 3

    def test_the_statement_ends_with_the_operation(self, repo: Path, pair: tuple[str, str]) -> None:
        from src.infrastructure.write.artifact_write import single_write  # noqa: PLC0415

        with single_write.written_in_place():
            pass
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            _relate(repo, pair[1], pair[0])

        assert _state(repo) == before


class TestATransactionOfOneFile:
    """One file is replaced by one rename, which is all or nothing by itself; the log is for several."""

    def test_is_published_without_a_log(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from src.infrastructure.write.artifact_write import batch_transaction  # noqa: PLC0415

        def no_log(**_: object) -> None:
            raise AssertionError("a log was written for a transaction of one file")

        monkeypatch.setattr(batch_transaction, "write_transaction_intent", no_log)

        mine = _entity(repo, "Mine", "open")
        edited = mcp.artifact_edit_entity(artifact_id=mine, summary="described", dry_run=False, repo_root=str(repo))

        assert edited["wrote"] and "described" in _entity_file(repo, mine).read_text()
        assert _transactions_left(repo) == []

    def test_of_several_files_keeps_its_log(self, repo: Path, pair: tuple[str, str]) -> None:
        """A rename moves the entity and rewrites the relation that names it: two groups, three files."""
        from src.infrastructure.write.artifact_write import batch_transaction  # noqa: PLC0415

        mine, theirs = pair
        assert _relate(repo, theirs, mine)["wrote"]
        logged: list[int] = []
        write_intent = batch_transaction.write_transaction_intent

        def counting(**given: object) -> None:
            logged.append(len(given["manifest"].entries))  # type: ignore[attr-defined]
            write_intent(**given)  # type: ignore[arg-type]

        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(batch_transaction, "write_transaction_intent", counting)
            renamed = mcp.artifact_edit_entity(
                artifact_id=mine, name="Mine renamed", dry_run=False, repo_root=str(repo),
            )

        assert renamed["wrote"], renamed
        assert logged and all(files > 1 for files in logged)

    def test_is_refused_where_the_file_changed_under_it(self, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Somebody else's change to the same file, made between the write being computed and published."""
        from src.infrastructure.write.artifact_write import one_file_publication  # noqa: PLC0415
        from src.infrastructure.write.artifact_write.m4_transaction import TransactionRecoveryError  # noqa: PLC0415

        mine = _entity(repo, "Mine", "open")
        file = _entity_file(repo, mine)
        judged = one_file_publication.refuse_effects_outside_the_writers_scope

        def changed_meanwhile(*given: object, **named: object) -> None:
            judged(*given, **named)  # type: ignore[arg-type]
            file.write_text(file.read_text() + "\nsomebody else was here\n")

        monkeypatch.setattr(one_file_publication, "refuse_effects_outside_the_writers_scope", changed_meanwhile)

        with pytest.raises(TransactionRecoveryError, match="Third state"):
            mcp.artifact_edit_entity(artifact_id=mine, summary="mine", dry_run=False, repo_root=str(repo))

        assert "somebody else was here" in file.read_text() and "summary: mine" not in file.read_text()

    def test_removes_a_file_as_one_too(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair
        made = _relate(repo, mine, theirs)
        outgoing = repo / str(made["path"])
        assert outgoing.is_file()

        removed = mcp.artifact_edit_connection(
            source_entity=mine, target_entity=theirs, connection_type=INFLUENCE, operation="remove",
            dry_run=False, repo_root=str(repo),
        )

        assert removed["wrote"] and not outgoing.exists() and _transactions_left(repo) == []


_ADR = "## Context\n\nContext.\n\n## Decision\n\nDecision.\n\n## Consequences\n\nConsequences.\n"


def _document(repo: Path, title: str, group: str) -> dict[str, object]:
    return mcp.artifact_create_document(
        doc_type="adr", title=title, body=_ADR, group=group, dry_run=False, repo_root=str(repo),
    )


class TestDocumentsForAWriterOfOneSpace:
    def test_creates_edits_and_deletes_their_own(self, repo: Path) -> None:
        with writing_with(lambda: OF_OPEN):
            made = _document(repo, "Ours", "open")
            assert made["wrote"], made
            mine = str(made["artifact_id"])
            edited = mcp.artifact_edit_document(
                artifact_id=mine, title="Ours, retitled", dry_run=False, repo_root=str(repo),
            )
            assert edited["wrote"], edited
            assert "Ours, retitled" in (repo / str(edited["path"])).read_text()
            deleted = artifact_delete_document(artifact_id=mine, dry_run=False, repo_root=str(repo))

        assert deleted["wrote"], deleted
        assert not (repo / str(edited["path"])).exists() and _transactions_left(repo) == []

    def test_is_refused_creating_one_outside_it(self, repo: Path) -> None:
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            _document(repo, "Planted", "closed")

        assert _state(repo) == before and _transactions_left(repo) == []

    def test_is_refused_editing_deleting_and_taking_one_outside_it(self, repo: Path) -> None:
        theirs = str(_document(repo, "Theirs", "closed")["artifact_id"])
        before = _state(repo)

        for attempt in (
            lambda: mcp.artifact_edit_document(artifact_id=theirs, title="Defaced", dry_run=False, repo_root=str(repo)),
            lambda: mcp.artifact_edit_document(artifact_id=theirs, group="open", dry_run=False, repo_root=str(repo)),
            lambda: artifact_delete_document(artifact_id=theirs, dry_run=False, repo_root=str(repo)),
        ):
            with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
                attempt()

        assert _state(repo) == before and _transactions_left(repo) == []


def _diagram(repo: Path, name: str, group: str, entity: str) -> dict[str, object]:
    return mcp.artifact_create_diagram(
        diagram_type="archimate-motivation", name=name, entity_ids=[entity], group=group, dry_run=False,
        repo_root=str(repo),
    )


def _pictures(repo: Path) -> list[str]:
    rendered = repo / "diagram-catalog" / "rendered"
    return sorted(str(path.relative_to(rendered)) for path in rendered.rglob("*") if path.is_file())


class TestDiagramsForAWriterOfOneSpace:
    def test_creates_edits_and_deletes_their_own_with_its_pictures(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, _ = pair
        with writing_with(lambda: OF_OPEN):
            made = _diagram(repo, "Ours", "open", mine)
            assert made["wrote"], made
            source = repo / str(made["path"])
            assert source.is_file() and source.is_relative_to(repo / "diagram-catalog" / "diagrams" / "open")
            drawn = _pictures(repo)
            assert any(name.endswith(".svg") for name in drawn), "the picture is published with its source"

            edited = mcp.artifact_edit_diagram(
                artifact_id=str(made["artifact_id"]), name="Ours, renamed", dry_run=False, repo_root=str(repo),
            )
            assert edited["wrote"], edited
            assert "Ours, renamed" in source.read_text()

            deleted = artifact_delete_diagram(
                artifact_id=str(made["artifact_id"]), dry_run=False, repo_root=str(repo),
            )

        assert deleted["wrote"], deleted
        assert not source.exists()
        assert _pictures(repo) == [], "a diagram that is gone takes its pictures with it"
        assert _transactions_left(repo) == []

    def test_is_refused_creating_one_outside_it(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, _ = pair
        before, drawn = _state(repo), _pictures(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            _diagram(repo, "Planted", "closed", mine)

        assert _state(repo) == before and _pictures(repo) == drawn and _transactions_left(repo) == []
        assert not list((repo / "diagram-catalog" / "diagrams").rglob("*planted*"))

    def test_is_refused_editing_deleting_and_taking_one_outside_it(self, repo: Path, pair: tuple[str, str]) -> None:
        _, theirs_entity = pair
        theirs = str(_diagram(repo, "Theirs", "closed", theirs_entity)["artifact_id"])
        before, drawn = _state(repo), _pictures(repo)
        sources = sorted(str(path) for path in (repo / "diagram-catalog" / "diagrams").rglob("*.puml"))

        for attempt in (
            lambda: mcp.artifact_edit_diagram(artifact_id=theirs, name="Defaced", dry_run=False, repo_root=str(repo)),
            lambda: mcp.artifact_edit_diagram(artifact_id=theirs, group="open", dry_run=False, repo_root=str(repo)),
            lambda: artifact_delete_diagram(artifact_id=theirs, dry_run=False, repo_root=str(repo)),
        ):
            with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
                attempt()

        assert _state(repo) == before and _pictures(repo) == drawn
        assert sorted(str(path) for path in (repo / "diagram-catalog" / "diagrams").rglob("*.puml")) == sources


ASSOCIATION = "archimate-association"


def _associate(repo: Path, source: str, target: str) -> dict[str, object]:
    return mcp.artifact_add_connection(
        source_entity=source, connection_type=ASSOCIATION, target_entity=target, dry_run=False,
        repo_root=str(repo),
    )


class TestARelationThatIsEitherEnds:
    """An association says the same of both ends, and the ontology gives it to either (`ownership`). It is
    stored beside whichever end it was written from; an editor of the other end makes, changes and
    removes it all the same. A relation one end states about another stays that end's."""

    def test_is_made_changed_and_removed_from_the_other_end(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair

        with writing_with(lambda: OF_OPEN):
            made = _associate(repo, theirs, mine)
            assert made["wrote"], made
            stored = repo / str(made["path"])
            assert stored.is_relative_to(repo / "projects" / "closed"), "it is stored beside the other end"
            changed = mcp.artifact_edit_connection(
                source_entity=theirs, target_entity=mine, connection_type=ASSOCIATION, description="ours",
                dry_run=False, repo_root=str(repo),
            )
            assert changed["wrote"] and "ours" in stored.read_text()
            removed = mcp.artifact_edit_connection(
                source_entity=theirs, target_entity=mine, connection_type=ASSOCIATION, operation="remove",
                dry_run=False, repo_root=str(repo),
            )

        assert removed["wrote"] and not stored.exists()
        assert _transactions_left(repo) == []

    def test_is_not_theirs_where_they_write_neither_end(self, repo: Path, pair: tuple[str, str]) -> None:
        _, theirs = pair
        also_theirs = _entity(repo, "Also theirs", "closed")
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            _associate(repo, theirs, also_theirs)

        assert _state(repo) == before

    def test_gives_no_right_to_a_directed_relation_in_the_same_file(self, repo: Path, pair: tuple[str, str]) -> None:
        """The association with mine and an influence on mine are stated in one file, beside theirs.
        The writer of mine's group may remove the first and not touch the second."""
        mine, theirs = pair
        assert _associate(repo, theirs, mine)["wrote"]
        assert _relate(repo, theirs, mine)["wrote"]
        before = _state(repo)

        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_edit_connection(
                source_entity=theirs, target_entity=mine, connection_type=INFLUENCE, description="rewritten",
                dry_run=False, repo_root=str(repo),
            )
        assert _state(repo) == before

        with writing_with(lambda: OF_OPEN):
            removed = mcp.artifact_edit_connection(
                source_entity=theirs, target_entity=mine, connection_type=ASSOCIATION, operation="remove",
                dry_run=False, repo_root=str(repo),
            )

        assert removed["wrote"], removed
        left = (repo / str(removed["path"])).read_text()
        assert f"### {INFLUENCE} → {mine}" in left and ASSOCIATION not in left


class TestAReferenceToAnEnterpriseArtifact:
    """Relating to an artifact the enterprise owns needs a reference here that stands for it. The write
    path makes one as a consequence of the write; it is stored outside any group the writer was given."""

    def _referenced(self, repo: Path) -> object:
        from src.application.artifacts.repository import ArtifactRepository  # noqa: PLC0415
        from src.application.artifacts.visibility import UNRESTRICTED  # noqa: PLC0415
        from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
        from src.infrastructure.mcp.artifact_mcp.context import roots_key, verifier_for  # noqa: PLC0415
        from src.infrastructure.write.artifact_write.global_artifact_reference import (  # noqa: PLC0415
            ensure_global_artifact_reference,
        )

        return ensure_global_artifact_reference(
            engagement_repo=ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED),
            engagement_root=repo, verifier=verifier_for(roots_key([repo]), include_registry=False),
            clear_repo_caches=lambda _path: None, global_artifact_id="CAP@1700000000.EntCap.payments",
            global_artifact_name="Payments", global_artifact_type="entity",
            global_artifact_entity_type="capability",
        )

    def test_is_made_for_a_writer_of_one_space_and_published_whole(self, repo: Path) -> None:
        with writing_with(lambda: OF_OPEN):
            made = self._referenced(repo)

        assert made.wrote, made  # type: ignore[attr-defined]
        stored = made.path  # type: ignore[attr-defined]
        assert stored.is_file() and stored.is_relative_to(repo), "the answer names the live file"
        assert not stored.is_relative_to(repo / "projects" / "open"), "it is not in the writer's group"
        assert "CAP@1700000000.EntCap.payments" in stored.read_text()
        assert _transactions_left(repo) == []


class TestAChangeOutsideAnyTransaction:
    """The net under the rule. An operation open to a confined writer publishes through a transaction; if
    one ever wrote the repository in place instead, the write is refused where it is made."""

    def test_is_refused_to_a_writer_of_one_space_by_each_way_of_changing_a_file(self, repo: Path) -> None:
        from src.infrastructure.write.artifact_write import repository_files as files  # noqa: PLC0415

        inside = repo / "projects" / "open" / "model" / "written-in-place.md"
        inside.parent.mkdir(parents=True, exist_ok=True)
        inside.write_text("as it was", encoding="utf-8")
        attempts = (
            lambda: files.write_file(inside, "changed"),
            lambda: files.write_file_atomically(inside, "changed"),
            lambda: files.write_file_bytes(inside, b"changed"),
            lambda: files.remove_file(inside),
            lambda: files.rename_file(inside, inside.with_name("moved.md")),
            lambda: files.rename_file(inside.with_name("other.md"), inside),
        )

        for attempt in attempts:
            with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
                attempt()

        assert inside.read_text(encoding="utf-8") == "as it was", "even in the group they may write"
        assert not inside.with_name("moved.md").exists()

    def test_is_made_for_a_writer_of_everything_and_for_work_nobody_bound_a_writer_for(self, repo: Path) -> None:
        from src.infrastructure.write.artifact_write import repository_files as files  # noqa: PLC0415

        target = repo / "model" / "written-in-place.md"
        files.write_file(target, "one")
        files.write_file_atomically(target, "two")
        files.rename_file(target, target.with_name("moved.md"))
        files.remove_file(target.with_name("moved.md"))

        assert not target.exists() and not target.with_name("moved.md").exists()

    def test_an_operation_that_writes_in_place_is_refused_whole(self, repo: Path) -> None:
        """Icons are shared by the engagement and are not written through a transaction. Whatever the
        decision says, a confined writer cannot make one: the write itself refuses."""
        before = _state(repo)

        import base64  # noqa: PLC0415

        drawn = b"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'><rect width='10' height='10'/></svg>"
        with writing_with(lambda: OF_OPEN), pytest.raises(OutsideYourScope):
            mcp.artifact_create_icon(
                name="Planted", attribution="drawn for this test", source_format="svg",
                content_base64=base64.b64encode(drawn).decode(), dry_run=False, repo_root=str(repo),
            )

        assert _state(repo) == before


class TestTheToolsAnswerAsTheirCallerReads:
    """The MCP tools reach the same operations by another road: their own registry, no request handler.
    A caller who reads and writes one space is told of another space's artifact what they are told of
    one that does not exist."""

    @staticmethod
    def _refusal(act: object) -> str:
        with reading_with(lambda: OF_OPEN), writing_with(lambda: OF_OPEN), pytest.raises(ValueError) as refused:
            act()  # type: ignore[operator]
        return f"{type(refused.value).__name__}: {refused.value}"

    @pytest.mark.parametrize("dry_run", [True, False])
    def test_editing_and_deleting_an_entity_they_cannot_read(
        self, repo: Path, pair: tuple[str, str], dry_run: bool,
    ) -> None:
        _, theirs = pair
        nothing = "VAL@1700000001.NoSuch.nothing"
        before = _state(repo)

        for tool in (
            lambda artifact_id: mcp.artifact_edit_entity(
                artifact_id=artifact_id, summary="defaced", dry_run=dry_run, repo_root=str(repo)),
            lambda artifact_id: mcp.artifact_delete_entity(
                artifact_id=artifact_id, dry_run=dry_run, repo_root=str(repo)),
        ):
            of_theirs = self._refusal(lambda tool=tool: tool(theirs))
            of_nothing = self._refusal(lambda tool=tool: tool(nothing))

            assert of_theirs.replace(theirs, "ID") == of_nothing.replace(nothing, "ID")
            assert "Theirs" not in of_theirs and "transactions" not in of_theirs

        assert _state(repo) == before

    def test_relating_to_an_entity_they_cannot_read(self, repo: Path, pair: tuple[str, str]) -> None:
        mine, theirs = pair
        nothing = "VAL@1700000001.NoSuch.nothing"

        def relate(target: str) -> object:
            return mcp.artifact_add_connection(
                source_entity=mine, connection_type=INFLUENCE, target_entity=target, dry_run=False,
                repo_root=str(repo),
            )

        of_theirs = self._refusal(lambda: relate(theirs))
        of_nothing = self._refusal(lambda: relate(nothing))

        assert of_theirs.replace(theirs, "ID") == of_nothing.replace(nothing, "ID")
