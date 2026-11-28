"""What "the repository" means is the engagement the current unit of work is bound to. [4b.1]

A backend may serve several engagements. Every accessor of the REST layer's state answers for the one
that was bound, and for none where several are served and nothing was bound — never for whichever was
served first or last.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi import HTTPException

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import _served, state
from tests.support.search_visibility_fixtures import entity_md, write_file


def _engagement(tmp_path: Path, name: str, *, read_only: bool = False) -> _served.ServedEngagement:
    root = tmp_path / "engagements" / name / "architecture-repository"
    aid = f"REQ@1000000{abs(hash(name)) % 900 + 100}.Only.only-in-{name.lower()}"
    write_file(root / "model" / "motivation" / "requirement" / f"{aid}.md", entity_md(aid, "requirement", name))
    repo = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    return _served.ServedEngagement(name, repo, root, None, read_only=read_only)


def _names_read() -> set[str]:
    return {record.name for record in state.get_repo().list_entities()}


class TestOneEngagementServed:
    def test_work_that_binds_none_means_that_one(self, tmp_path: Path) -> None:
        only = _engagement(tmp_path, "ENG-A")
        state.init_state(only.repo, only.root, None, name="ENG-A")

        assert _names_read() == {"ENG-A"}
        assert state.maybe_engagement_root() == only.root

    def test_binding_another_name_means_no_engagement_and_not_the_one_there_is(self, tmp_path: Path) -> None:
        only = _engagement(tmp_path, "ENG-A")
        state.init_state(only.repo, only.root, None, name="ENG-A")

        with _served.serving("ENG-B"):
            assert state.maybe_get_repo() is None and state.maybe_engagement_root() is None
            with pytest.raises(HTTPException):
                state.get_repo()


class TestSeveralServed:
    @pytest.fixture(autouse=True)
    def two(self, tmp_path: Path) -> None:
        _served.serve(_engagement(tmp_path, "ENG-A"))
        _served.serve(_engagement(tmp_path, "ENG-B", read_only=True), beside_the_others=True)

    def test_each_binding_reads_its_own(self) -> None:
        with _served.serving("ENG-A"):
            first, first_root = _names_read(), state.maybe_engagement_root()
        with _served.serving("ENG-B"):
            second, second_root = _names_read(), state.maybe_engagement_root()

        assert (first, second) == ({"ENG-A"}, {"ENG-B"})
        assert first_root != second_root and state.configured_roots() == []

    def test_its_flags_are_its_own(self) -> None:
        with _served.serving("ENG-A"):
            assert not state.is_read_only()
        with _served.serving("ENG-B"):
            assert state.is_read_only()

    def test_work_that_binds_none_has_no_engagement(self) -> None:
        assert state.maybe_get_repo() is None and state.whole_repo() is None
        assert not state.is_read_only() and not state.is_admin_mode()
        with pytest.raises(HTTPException):
            state.get_repo()

    def test_two_threads_bound_to_two_engagements_do_not_see_each_others(self) -> None:
        seen: dict[str, list[set[str]]] = {"ENG-A": [], "ENG-B": []}
        together = threading.Barrier(2)

        def work(name: str) -> None:
            with _served.serving(name):
                together.wait(timeout=10)
                for _ in range(50):
                    seen[name].append(_names_read())

        threads = [threading.Thread(target=work, args=(name,)) for name in seen]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert all(read == {name} for name, reads in seen.items() for read in reads)
        assert all(len(reads) == 50 for reads in seen.values())
