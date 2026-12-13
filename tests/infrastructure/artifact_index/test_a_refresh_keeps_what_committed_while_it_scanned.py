"""A full refresh never replaces the index with a picture older than what the index already holds.

`refresh()` reads every file first and takes the write lock only to swap the result in. A write that
committed in between — written to disk after the scan read that directory, and applied through
`apply_file_changes` — was in the index for that moment and then gone: the swap installed the scan,
which had never seen the file. Nothing put it back, because the watcher recognises the file as the echo
of a write already applied and drops it. Over MCP that read as "There is no live change 'PCH@…'" from
the step right after the one that recorded the change.

The interleaving is injected, not waited for: the scan is held after it has read every mount, the write
happens, and then the scan is let go.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from src.domain.ontology_representation.artifact_types import RepoMount
from src.infrastructure.artifact_index import service as index_service
from src.infrastructure.artifact_index.service import ArtifactIndex

from ._combined_fixtures import ENG_B, build_two_repo_fixture, write_entity

_ADDED = "REQ@7.engAdd.engAdd"
_WAIT_S = 10.0


def _index(tmp_path: Path) -> tuple[ArtifactIndex, Path]:
    engagement, enterprise = build_two_repo_fixture(tmp_path)
    index = ArtifactIndex([
        RepoMount(root=engagement, scope="engagement", engagement_label="ENG"),
        RepoMount(root=enterprise, scope="enterprise", engagement_label="ENG"),
    ])
    index.refresh()
    return index, engagement


@contextmanager
def _refresh_held_after_its_scan(
    index: ArtifactIndex, monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[], None]]:
    """Start a refresh on another thread and hold it once it has read every mount.

    Yields the function that lets it go and waits for it to finish.
    """
    scanned, resume = threading.Event(), threading.Event()
    calls = {"n": 0}
    original = index_service.scan_mount
    holder = threading.get_ident()

    def scan_then_hold(*args: object, **kwargs: object) -> None:
        original(*args, **kwargs)  # type: ignore[arg-type]
        if threading.get_ident() == holder:
            return
        calls["n"] += 1
        if calls["n"] == len(index.repo_mounts):
            scanned.set()
            assert resume.wait(_WAIT_S), "the test never let the held refresh go"

    monkeypatch.setattr(index_service, "scan_mount", scan_then_hold)
    failures: list[BaseException] = []

    def run() -> None:
        try:
            index.refresh()
        except BaseException as exc:  # noqa: BLE001 — re-raised on the test's thread below
            failures.append(exc)

    worker = threading.Thread(target=run, name="held-refresh")
    worker.start()
    assert scanned.wait(_WAIT_S), "the refresh never finished its scan"

    def release() -> None:
        resume.set()
        worker.join(_WAIT_S)
        assert not worker.is_alive(), "the held refresh did not finish"
        if failures:
            raise failures[0]

    try:
        yield release
    finally:
        resume.set()
        worker.join(_WAIT_S)


def test_a_file_written_and_applied_during_the_scan_survives_the_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    index, engagement = _index(tmp_path)
    try:
        with _refresh_held_after_its_scan(index, monkeypatch) as release:
            path = engagement / "model" / "motivation" / "requirement" / f"{_ADDED}.md"
            write_entity(path, _ADDED, "Written while the scan was held")
            index.apply_file_changes([path])
            assert index.get_entity(_ADDED) is not None
            release()
        assert index.get_entity(_ADDED) is not None, "the refresh swapped out a write that committed after its scan"
        assert _ADDED in index.engagement_entity_ids()
    finally:
        index.close()


def test_a_file_deleted_and_applied_during_the_scan_stays_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    index, _engagement = _index(tmp_path)
    try:
        record = index.get_entity(ENG_B)
        assert record is not None
        with _refresh_held_after_its_scan(index, monkeypatch) as release:
            record.path.unlink()
            index.apply_file_changes([record.path])
            assert index.get_entity(ENG_B) is None
            release()
        assert index.get_entity(ENG_B) is None, "the refresh restored a file deleted after its scan"
    finally:
        index.close()


def test_a_refresh_that_scanned_earlier_does_not_replace_one_that_scanned_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file written without an apply is seen by the later refresh; the earlier one must not undo it."""
    index, engagement = _index(tmp_path)
    try:
        with _refresh_held_after_its_scan(index, monkeypatch) as release:
            path = engagement / "model" / "motivation" / "requirement" / f"{_ADDED}.md"
            write_entity(path, _ADDED, "Seen only by the later scan")
            index.refresh()
            assert index.get_entity(_ADDED) is not None
            release()
        assert index.get_entity(_ADDED) is not None, "an older scan replaced a newer one"
    finally:
        index.close()
