"""SSE event bus and /api/events streaming endpoint."""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from src.application.addressed_engagement import addressed_engagement
from src.application.server_locations import without_locations
from src.infrastructure.backend.shutdown import shutdown_signal
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._openapi import TAG_PLATFORM, media_response

logger = logging.getLogger(__name__)

#: The key an event carries its engagement under between publisher and stream; never sent to a client.
ENGAGEMENT = "_engagement"
router = APIRouter(tags=[TAG_PLATFORM])


def _places() -> dict[Path, tuple[str, str | None]]:
    """Every served repository's location on disk, with the tier it is named by on the stream and the engagement
    it is (None for the enterprise repository, which every engagement reads)."""
    places: dict[Path, tuple[str, str | None]] = {}
    for served in _served.served():
        for root, place in ((served.enterprise_root, ("enterprise", None)), (served.root, ("engagement", served.name))):
            if root is not None:
                places[root] = place
    return places


def _placed(event: dict[str, Any], repository: Path | None) -> dict[str, Any]:
    """`event` as the stream may carry it: the repository it is about named by its tier and marked with its
    engagement, and its text with no place on the server's disk in it — a served repository's location named by
    its tier, any other absolute path by a neutral placeholder (`server_locations`).

    Where anything is on the server's disk is not a reader's to know (9.1). It stays here, in the bus."""
    places = _places()
    tiers = {root: tier for root, (tier, _engagement) in places.items()}
    placed = {
        key: without_locations(value, tiers) if isinstance(value, str) else value for key, value in event.items()
    }
    if repository is None:
        return placed
    by_spelling = {spelled: place for root, place in places.items() for spelled in (str(root), str(root.resolve()))}
    tier, engagement = by_spelling.get(str(repository), by_spelling.get(str(repository.resolve()), (None, None)))
    return {
        **placed, **({"repo": tier} if tier is not None else {}),
        **({ENGAGEMENT: engagement} if engagement is not None else {}),
    }


class EventBus:
    """Async-safe event bus for broadcasting SSE events to multiple subscribers."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._lock = asyncio.Lock()

    @staticmethod
    def _coalesce_key(event: dict[str, Any]) -> tuple[str, str | None, str | None] | None:
        event_type = str(event.get("type", "message"))
        if event_type in {"artifact_write_completed", "sync_status_changed", "sync_repository_updated"}:
            repo, engagement = event.get("repo"), event.get(ENGAGEMENT)
            # By engagement too: one engagement's newer signal replaces its own older one, never another's.
            return (
                event_type, str(repo) if isinstance(repo, str) else None,
                str(engagement) if isinstance(engagement, str) else None,
            )
        return None

    @staticmethod
    def _coalesce_queue(
        queue: asyncio.Queue[dict[str, Any]], key: tuple[str, str | None, str | None],
    ) -> None:
        raw_queue = getattr(queue, "_queue", None)
        if not isinstance(raw_queue, deque):
            return
        filtered = deque(item for item in raw_queue if EventBus._coalesce_key(item) != key)
        if len(filtered) != len(raw_queue):
            raw_queue.clear()
            raw_queue.extend(filtered)

    async def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        """Subscribe to the event bus. Returns a queue of events."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        async with self._lock:
            self._subscribers.add(q)
        return q

    async def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        """Unsubscribe from the event bus."""
        async with self._lock:
            self._subscribers.discard(q)

    async def publish(self, event: dict[str, Any], *, repository: Path | None = None) -> None:
        """Publish an event to all subscribers. Drops slow subscribers.

        An event about a `repository` is marked with that repository's engagement, and one published by work
        about one engagement with that engagement, so a stream of another engagement does not carry it. Work
        about none — a pull of the enterprise repository, a process-wide state — publishes to every stream.
        The repository is named on the stream by its tier, never by where it is on disk (`_placed`).
        """
        event = _placed(event, repository)
        if ENGAGEMENT not in event and (engagement := addressed_engagement()) is not None:
            event = {**event, ENGAGEMENT: engagement}
        coalesce_key = self._coalesce_key(event)
        async with self._lock:
            dead = []
            for q in self._subscribers:
                try:
                    if coalesce_key is not None:
                        self._coalesce_queue(q, coalesce_key)
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    dead.append(q)
            for q in dead:
                self._subscribers.discard(q)


event_bus = EventBus()  # module-level singleton

#: How long a stream waits for an event before emitting a heartbeat.
_HEARTBEAT_SECONDS = 15.0

async def _next_event(
    queue: asyncio.Queue[dict[str, Any]], stopping: asyncio.Event
) -> dict[str, Any] | None:
    """The next event, or ``None`` when the heartbeat is due or the process is stopping.

    Races the queue against the stop signal rather than waiting on the queue alone: a stream blocked
    in `queue.get()` would otherwise hold its connection open until the next heartbeat, and one
    heartbeat is longer than the whole connection-drain budget (`shutdown.DRAIN_SECONDS`).
    """
    getter: asyncio.Future[dict[str, Any]] = asyncio.ensure_future(queue.get())
    waiting: asyncio.Future[bool] = asyncio.ensure_future(stopping.wait())
    try:
        done, _pending = await asyncio.wait(
            {getter, waiting}, timeout=_HEARTBEAT_SECONDS, return_when=asyncio.FIRST_COMPLETED,
        )
    finally:
        for task in (getter, waiting):
            if not task.done():
                task.cancel()
    return getter.result() if getter in done else None


def _is_for(event: dict[str, Any], engagement: _served.ServedEngagement | None) -> bool:
    """Whether a stream of `engagement` carries `event`.

    By the mark the bus left: the engagement of the repository the event is about, or of the work that
    published it. An unmarked event is the process's and goes to everyone. A stream of no engagement in
    particular — the one stream of a backend that serves one — carries everything.
    """
    if engagement is None:
        return True
    marked = event.get(ENGAGEMENT)
    return marked is None or bool(marked == engagement.name)


def _as_a_signal(event: dict[str, Any]) -> dict[str, Any]:
    """`event` for a reader who does not read everything: that something of this type happened.

    An event names no artifact — it tells a page to ask again, and what the page then gets is its reader's
    own. But some carry text somebody wrote or a tool printed: a commit message, a branch name, the error
    of a failed pull. That text may speak of content the reader has no part in, and no rule could say
    which words do, so none of it is sent.
    """
    return {"type": event.get("type", "message")}


async def _event_stream(
    queue: asyncio.Queue[dict[str, Any]], reads_everything: Callable[[], bool] = lambda: True,
    engagement: _served.ServedEngagement | None = None,
) -> AsyncGenerator[str, None]:
    """Stream events from the queue with heartbeat, ending when the process stops.

    `reads_everything` is asked for each event, not once: a stream stays open while roles change.

    Ending on the shutdown signal is not a courtesy: uvicorn will not run the lifespan teardown
    until open connections drain, so a stream that outlives the signal is what stops the process
    from stopping. See ``backend.shutdown`` for the contract this observes.
    """
    stopping = shutdown_signal.waiter()
    try:
        while not shutdown_signal.is_set():
            event = await _next_event(queue, stopping)
            if event is None:
                if shutdown_signal.is_set():
                    break
                # Heartbeat: the only thing that reveals a connection the peer has abandoned.
                yield "event: heartbeat\ndata: {}\n\n"
                continue
            if not _is_for(event, engagement):
                continue
            event_type = event.get("type", "message")
            event = {key: value for key, value in event.items() if key != ENGAGEMENT}
            sent = event if reads_everything() else _as_a_signal(event)
            yield f"event: {event_type}\ndata: {json.dumps(sent)}\n\n"
        # Named, so a client can tell an orderly server shutdown from a dropped connection and
        # reconnect deliberately instead of treating it as an error.
        yield "event: shutdown\ndata: {}\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        shutdown_signal.release(stopping)
        await event_bus.unsubscribe(queue)


@router.get("/api/events",
    response_class=StreamingResponse,
    responses=media_response("text/event-stream", "Server-sent events until the client leaves"))
async def stream_events(request: Request) -> StreamingResponse:
    """SSE endpoint for real-time event streaming."""
    access, principal = access_dependency(request), principal_of(request)
    queue = await event_bus.subscribe()
    return StreamingResponse(
        _event_stream(
            queue, lambda: access.visibility_of(principal).is_unrestricted,
            # The engagement the address named; where it named none, the one served if there is one.
            _served.current() if len(_served.served()) > 1 or _served.bound_name() is not None else None,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
