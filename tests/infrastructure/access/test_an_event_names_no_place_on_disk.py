"""No event on the stream says where a repository is on the server's disk. [9.1]

Old behaviour: a pull or merge that moved a repository published ``sync_repository_updated`` with
``"repo": "/abs/path/to/the/checkout"``, and every other sync event did the same, so an engagement reader whose
read scope is unrestricted — no administrator — was sent the server's filesystem layout on the event stream.
The stream also routed an unmarked event by comparing that path with the served roots.

Now a publisher hands the bus the repository it is about, the bus marks the event with that repository's
engagement and names the repository by its tier (``engagement`` or ``enterprise``), and the path stays inside
the bus. A repository's location quoted in an event's text is replaced by its tier too.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.infrastructure.backend.arch_backend_app import _on_repo_changed
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers.events import _event_stream, event_bus


@pytest.fixture()
def roots(tmp_path: Path) -> Any:
    """Two engagements served over one enterprise repository, each on its own disk location."""
    placed = SimpleNamespace(a=tmp_path / "eng-a", b=tmp_path / "eng-b", enterprise=tmp_path / "enterprise")
    for path in vars(placed).values():
        path.mkdir()
    refreshed = SimpleNamespace(refresh=lambda: None)
    _served.serve(_served.ServedEngagement("ENG-A", refreshed, placed.a, placed.enterprise))  # type: ignore[arg-type]
    _served.serve(
        _served.ServedEngagement("ENG-B", refreshed, placed.b, placed.enterprise),  # type: ignore[arg-type]
        beside_the_others=True,
    )
    yield placed
    _served.serve_none()


def _streamed(to: str, publish: Any) -> list[dict[str, Any]]:
    """What a reader of everything in `to` is sent while `publish` runs."""
    async def run() -> list[dict[str, Any]]:
        queue = await event_bus.subscribe()
        await publish()
        await event_bus.publish({"type": "the-end"})
        stream = _event_stream(queue, lambda: True, _served.find(to))
        got: list[dict[str, Any]] = []
        try:
            while True:
                frame = await anext(stream)
                got.append(json.loads(frame.strip().split("\n", 1)[1].removeprefix("data: ")))
                if got[-1]["type"] == "the-end":
                    return got[:-1]
        finally:
            await stream.aclose()

    return asyncio.run(run())


def test_a_repository_change_reaches_its_engagement_without_its_location(roots: Any) -> None:
    got = _streamed("ENG-A", lambda: _on_repo_changed(roots.a))

    assert [event["type"] for event in got] == ["sync_repository_updated"]
    assert got[0]["repo"] == "engagement"
    assert str(roots.a) not in json.dumps(got) and "/" not in got[0]["repo"]


def test_another_engagements_repository_change_is_not_carried(roots: Any) -> None:
    assert _streamed("ENG-B", lambda: _on_repo_changed(roots.a)) == []


def test_the_enterprise_repository_is_named_by_its_tier_to_every_engagement(roots: Any) -> None:
    for engagement in ("ENG-A", "ENG-B"):
        got = _streamed(engagement, lambda: _on_repo_changed(roots.enterprise))

        assert [event["repo"] for event in got] == ["enterprise"]
        assert str(roots.enterprise) not in json.dumps(got)


def test_a_location_quoted_in_an_events_text_is_named_by_its_tier(roots: Any) -> None:
    async def failed() -> None:
        await event_bus.publish(
            {"type": "sync_pull_failed", "error": f"fatal: cannot lock ref in '{roots.a}/.git'",
             "auto_unblock_in_seconds": 0},
            repository=roots.a,
        )

    [event] = _streamed("ENG-A", failed)

    assert str(roots.a) not in event["error"] and "engagement" in event["error"]


def test_an_absolute_path_no_served_repository_holds_is_not_quoted_on_the_stream(roots: Any) -> None:
    """Old behaviour: only the served repositories' locations were replaced, so git's words quoting a file
    elsewhere — its own configuration, a temporary folder, a home directory — reached the stream as written."""
    elsewhere = ("/etc/gitconfig", "/tmp/arch-sync-1234/index.lock", "~/.ssh/id_ed25519", r"C:\deploy\repo")

    async def failed() -> None:
        await event_bus.publish(
            {"type": "sync_pull_failed", "error": "fatal: " + ", ".join(f"'{path}'" for path in elsewhere),
             "auto_unblock_in_seconds": 0},
            repository=roots.a,
        )

    [event] = _streamed("ENG-A", failed)

    assert not [path for path in elsewhere if path in event["error"]], event["error"]
    assert event["error"].startswith("fatal: ")
