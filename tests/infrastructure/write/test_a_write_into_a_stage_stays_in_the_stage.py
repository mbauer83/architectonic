"""A write into a transaction's staging tree changes the stage and never the live repository — whatever
writes it.

The tree used to hold a link to each live file, with three functions of the standard library replaced
for the whole process to copy a file before it was written through its link. A write made any other way
— `write_bytes`, `open`, `os.replace`, `shutil`, a subprocess — went through the link into the live
repository, from inside a stage, and nothing said so. The tree holds copies now, so there is nothing to
intercept: every way of writing a file is tried here against a file the stage took from the live
repository, and the live file must be what it was.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write import repository_files as files
from src.infrastructure.write.artifact_write.batch_transaction import create_staging_repo
from src.infrastructure.write.artifact_write.staged_workspace import overlay_paths, stage_named_path

_WAS = "as the repository holds it\n"
_NOW = "as the transaction wrote it\n"


@pytest.fixture
def stage(tmp_path: Path) -> Iterator[tuple[Path, Path]]:
    """A live repository with one entity, and a transaction's stage over it."""
    live = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (live / "model" / "motivation").mkdir(parents=True)
    (live / "model" / "motivation" / "REQ@1.a.thing.md").write_text(_WAS, encoding="utf-8")
    staging, staged = create_staging_repo(live)
    try:
        yield live, staged
    finally:
        staging.cleanup()


def _in_a_subprocess(path: Path) -> None:
    subprocess.run([sys.executable, "-c", "import sys; open(sys.argv[1], 'w').write(sys.argv[2])", str(path), _NOW],
                   check=True)


def _replaced(path: Path) -> None:
    fresh = path.with_name("fresh")
    fresh.write_text(_NOW, encoding="utf-8")
    os.replace(fresh, path)


def _copied_over(path: Path) -> None:
    fresh = path.with_name("fresh")
    fresh.write_text(_NOW, encoding="utf-8")
    shutil.copyfile(fresh, path)


def _opened(path: Path) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(_NOW)


_WAYS_OF_WRITING: dict[str, Callable[[Path], None]] = {
    "Path.write_text": lambda path: path.write_text(_NOW, encoding="utf-8") and None,
    "Path.write_bytes": lambda path: path.write_bytes(_NOW.encode()) and None,
    "open for writing": _opened,
    "os.replace": _replaced,
    "shutil.copyfile": _copied_over,
    "a subprocess": _in_a_subprocess,
    "repository_files.write_file": lambda path: files.write_file(path, _NOW),
    "repository_files.write_file_atomically": lambda path: files.write_file_atomically(path, _NOW),
    "repository_files.write_file_bytes": lambda path: files.write_file_bytes(path, _NOW.encode()),
}


@pytest.mark.parametrize("way", sorted(_WAYS_OF_WRITING))
def test_a_file_the_stage_took_from_the_repository_is_written_in_the_stage(
    stage: tuple[Path, Path], way: str,
) -> None:
    live, staged = stage
    held = live / "model" / "motivation" / "REQ@1.a.thing.md"
    taken = stage_named_path(staged / "model" / "motivation" / "REQ@1.a.thing.md")
    assert taken.read_text(encoding="utf-8") == _WAS and not taken.is_symlink()

    _WAYS_OF_WRITING[way](taken)

    assert taken.read_text(encoding="utf-8") == _NOW
    assert held.read_text(encoding="utf-8") == _WAS, f"{way} wrote the live repository from inside a stage"


def test_a_file_listed_by_the_stage_is_a_copy_too(stage: tuple[Path, Path]) -> None:
    live, staged = stage

    [listed] = list(overlay_paths(staged / "model", ("*.md",)))
    listed.write_bytes(_NOW.encode())

    assert not listed.is_symlink()
    assert (live / "model" / "motivation" / "REQ@1.a.thing.md").read_text(encoding="utf-8") == _WAS


@pytest.mark.parametrize("remove", ["repository_files.remove_file", "Path.unlink"])
def test_removing_it_in_the_stage_leaves_the_live_file(stage: tuple[Path, Path], remove: str) -> None:
    live, staged = stage
    held = live / "model" / "motivation" / "REQ@1.a.thing.md"
    named = staged / "model" / "motivation" / "REQ@1.a.thing.md"

    if remove == "Path.unlink":
        stage_named_path(named).unlink()
    else:
        files.remove_file(named)  # brings it in first: it was never asked for

    assert not named.exists() and held.read_text(encoding="utf-8") == _WAS


def test_a_removal_is_not_undone_by_the_next_listing(stage: tuple[Path, Path]) -> None:
    _, staged = stage
    files.remove_file(staged / "model" / "motivation" / "REQ@1.a.thing.md")

    assert list(overlay_paths(staged / "model", ("*.md",))) == []


def test_renaming_it_in_the_stage_leaves_the_live_file_and_lists_only_the_new_name(stage: tuple[Path, Path]) -> None:
    live, staged = stage
    old = staged / "model" / "motivation" / "REQ@1.a.thing.md"

    files.rename_file(old, old.with_name("REQ@1.a.thing-renamed.md"))

    assert (live / "model" / "motivation" / "REQ@1.a.thing.md").read_text(encoding="utf-8") == _WAS
    assert [path.name for path in overlay_paths(staged / "model", ("*.md",))] == ["REQ@1.a.thing-renamed.md"]


def test_staging_replaces_nothing_of_the_standard_library(stage: tuple[Path, Path]) -> None:
    """The three replacements are gone, and a stage being active puts none back."""
    assert Path.write_text is pathlib.Path.write_text and Path.write_text.__module__.startswith("pathlib")
    assert Path.unlink.__module__.startswith("pathlib")
    assert type(os.rename).__name__ == "builtin_function_or_method"
