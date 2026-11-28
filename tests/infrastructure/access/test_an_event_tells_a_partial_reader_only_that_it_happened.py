"""The event stream sends a reader who does not read everything the type of each event and nothing else. [4.4]

Events name no artifact, but some carry written text — a commit message, the error of a failed pull —
and that text may speak of content outside the reader's spaces.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from src.infrastructure.rest.routers.events import _event_stream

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
