"""Which relations files a writer changes by right of a relation's other end — decided on what changed in
the file, read before and after, and never on what a request named. [I-20, §6h]
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.visibility import Readable, VisibilityScope
from src.infrastructure.write.artifact_write.relation_ownership import (
    changed_relations,
    relation_files_owned_from_the_other_end,
)

_OF_OPEN = VisibilityScope.of([Readable("engagement", "connection", frozenset({"open"}))])
_HEAD = "---\nsource-entity: VAL@1.a.theirs\nversion: 0.1.0\nstatus: draft\n---\n\n<!-- §connections -->\n\n"


def _file(root: Path, *sections: str) -> Path:
    path = root / "projects" / "closed" / "model" / "motivation" / "value" / "VAL@1.a.theirs.outgoing.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_HEAD + "".join(f"### {section}\n\n" for section in sections), encoding="utf-8")
    return path


def _entity_files(live: Path) -> dict[str, Path]:
    return {
        "VAL@2.b.mine": live / "projects" / "open" / "model" / "motivation" / "value" / "VAL@2.b.mine.md",
        "VAL@3.c.other": live / "projects" / "closed" / "model" / "motivation" / "value" / "VAL@3.c.other.md",
    }


def _owned(live: Path, staged: Path, file: Path) -> bool:
    files = _entity_files(live)
    return file in relation_files_owned_from_the_other_end(
        [file], live_root=live, staged_root=staged, tier="engagement", scope=_OF_OPEN,
        is_either_ends=lambda conn_type: conn_type == "archimate-association",
        file_of_entity=files.get,
    )


@pytest.fixture
def trees(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "live", tmp_path / "staged"


class TestWhatChanged:
    def test_is_the_relations_that_differ_and_not_the_ones_that_stayed(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        before = _file(live, "archimate-association → VAL@2.b.mine", "archimate-influence → VAL@2.b.mine")
        after = _file(staged, "archimate-influence → VAL@2.b.mine", "archimate-serving → VAL@3.c.other")

        assert changed_relations(before, after) == {
            ("archimate-association", "VAL@2.b.mine"), ("archimate-serving", "VAL@3.c.other"),
        }

    def test_a_file_that_is_not_there_states_nothing(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        after = _file(staged, "archimate-association → VAL@2.b.mine")

        assert changed_relations(live / "absent.outgoing.md", after) == {("archimate-association", "VAL@2.b.mine")}

    def test_a_changed_description_is_a_changed_relation(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        before = _file(live, "archimate-association → VAL@2.b.mine")
        after = _file(staged, "archimate-association → VAL@2.b.mine\n\nNow described.")

        assert changed_relations(before, after) == {("archimate-association", "VAL@2.b.mine")}


class TestWhoseTheFileIs:
    def test_the_other_ends_writer_owns_a_change_of_an_association_only(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        _file(live, "archimate-influence → VAL@2.b.mine")
        after = _file(staged, "archimate-influence → VAL@2.b.mine", "archimate-association → VAL@2.b.mine")

        assert _owned(live, staged, after)

    def test_not_where_a_directed_relation_changed_with_it(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        _file(live, "archimate-influence → VAL@2.b.mine")
        after = _file(staged, "archimate-association → VAL@2.b.mine")  # the influence is gone as well

        assert not _owned(live, staged, after)

    def test_not_where_the_other_end_is_not_the_writers(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        after = _file(staged, "archimate-association → VAL@3.c.other")

        assert not _owned(live, staged, after)

    def test_not_where_the_other_end_is_nothing_this_repository_holds(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        after = _file(staged, "archimate-association → VAL@9.z.elsewhere")

        assert not _owned(live, staged, after)

    def test_not_where_nothing_changed_but_the_files_own_header(self, trees: tuple[Path, Path]) -> None:
        """A file changed and no relation in it: there is no other end to give a right."""
        live, staged = trees
        _file(live, "archimate-association → VAL@2.b.mine")
        after = _file(staged, "archimate-association → VAL@2.b.mine")
        after.write_text(after.read_text().replace("status: draft", "status: active"))

        assert not _owned(live, staged, after)

    def test_a_file_that_is_no_relations_file_is_never_owned_this_way(self, trees: tuple[Path, Path]) -> None:
        live, staged = trees
        entity = staged / "projects" / "closed" / "model" / "motivation" / "value" / "VAL@1.a.theirs.md"
        entity.parent.mkdir(parents=True)
        entity.write_text("### archimate-association → VAL@2.b.mine\n")

        assert not _owned(live, staged, entity)
