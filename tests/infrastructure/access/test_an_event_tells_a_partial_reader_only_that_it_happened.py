"""The event stream sends a reader who does not read everything the type of each event and nothing else. [4.4]

Events name no artifact, but some carry written text — a commit message, the error of a failed pull —
and that text may speak of content outside the reader's spaces.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from src.application.addressed_engagement import addressing
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers.events import _event_stream, event_bus

_SAVED = {"type": "sync_engagement_saved", "commit": "abc123", "pushed": True, "message": "Rework the Gamma widget"}


def _first(reads_everything: list[bool]) -> tuple[str, dict[str, Any]]:
    async def read() -> str:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        queue.put_nowait(_SAVED)
        stream = _event_stream(queue, lambda: reads_everything[0])
        try:
            return await anext(stream)
        finally:
            await stream.aclose()

    frame = asyncio.run(read())
    head, data = frame.strip().split("\n", 1)
    return head, json.loads(data.removeprefix("data: "))


def test_a_reader_of_everything_is_sent_the_event_whole() -> None:
    assert _first([True]) == ("event: sync_engagement_saved", _SAVED)


def test_a_partial_reader_is_sent_its_type_alone() -> None:
    assert _first([False]) == ("event: sync_engagement_saved", {"type": "sync_engagement_saved"})


def test_the_question_is_asked_for_each_event_so_a_narrowed_role_is_felt_on_an_open_stream() -> None:
    reads_everything = [True]

    async def read() -> list[str]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        stream = _event_stream(queue, lambda: reads_everything[0])
        try:
            queue.put_nowait(_SAVED)
            before = await anext(stream)
            reads_everything[0] = False
            queue.put_nowait(_SAVED)
            return [before, await anext(stream)]
        finally:
            await stream.aclose()

    before, after = asyncio.run(read())

    assert "Gamma" in before and "Gamma" not in after


class TestAStreamCarriesItsOwnEngagementsEvents:
    """[4b.1a] One bus serves every stream; an engagement's events reach that engagement's streams."""

    @staticmethod
    def _delivered(
        tmp_path: Path, publish: list[tuple[str | None, dict[str, Any]]], to: str,
        repositories: dict[int, Path] | None = None,
    ) -> list[dict[str, Any]]:
        first = _served.ServedEngagement("ENG-A", None, tmp_path / "a")  # type: ignore[arg-type]
        other = _served.ServedEngagement("ENG-B", None, tmp_path / "b")  # type: ignore[arg-type]
        _served.serve(first)
        _served.serve(other, beside_the_others=True)

        async def run() -> list[dict[str, Any]]:
            queue = await event_bus.subscribe()
            for index, (engagement, event) in enumerate(publish):
                with addressing(engagement):
                    await event_bus.publish(event, repository=(repositories or {}).get(index))
            await event_bus.publish({"type": "the-end"})
            stream = _event_stream(queue, lambda: True, _served.find(to))
            got = []
            try:
                while True:
                    frame = await anext(stream)
                    got.append(json.loads(frame.strip().split("\n", 1)[1].removeprefix("data: ")))
                    if got[-1]["type"] == "the-end":
                        return got[:-1]
            finally:
                await stream.aclose()

        return asyncio.run(run())

    def test_an_event_of_work_about_another_engagement_is_not_carried(self, tmp_path: Path) -> None:
        written = {"type": "artifact_write_completed"}

        got = self._delivered(tmp_path, [("ENG-B", written), ("ENG-A", written)], to="ENG-A")

        assert got == [written], "one, its own — and the mark is not sent"

    def test_one_engagements_signal_does_not_replace_anothers_in_the_queue(self, tmp_path: Path) -> None:
        """Signals of a kind are coalesced: the newer replaces the older. Across engagements that would
        lose the first one's."""
        written = {"type": "artifact_write_completed"}

        got = self._delivered(tmp_path, [("ENG-A", written), ("ENG-B", written)], to="ENG-A")

        assert got == [written]

    def test_an_event_about_another_engagements_repository_is_not_carried(self, tmp_path: Path) -> None:
        theirs = {"type": "sync_pull_completed", "commits_pulled": 2}
        mine = {"type": "sync_pull_completed", "commits_pulled": 1}

        got = self._delivered(
            tmp_path, [(None, theirs), (None, mine)], to="ENG-A", repositories={0: tmp_path / "b", 1: tmp_path / "a"},
        )

        assert got == [{**mine, "repo": "engagement"}], "its own, named by its tier and not by its location"

    def test_an_event_of_the_process_reaches_every_stream(self, tmp_path: Path) -> None:
        shared = {"type": "sync_enterprise_merged", "repo": "enterprise"}

        assert self._delivered(tmp_path, [(None, shared)], to="ENG-A") == [shared]
        assert self._delivered(tmp_path, [(None, shared)], to="ENG-B") == [shared]
