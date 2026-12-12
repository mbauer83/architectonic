"""Compose sync status for the addressed repositories and cache their Git measurements."""

from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from typing import Any

from src.application.sync_status import SyncMeasurements, read_sync_status
from src.domain.repository.upstream_standing import UpstreamStanding
from src.infrastructure.git import enterprise_sync_state, git_repository_state
from src.infrastructure.git.git_repository_state import UPSTREAM_BRANCH
from src.infrastructure.git.review_link import review_url_for
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers.rest_mutation_manifest import REST_MUTATION_MANIFEST
from src.infrastructure.write.mutation_executor_registry import authorization_snapshot

_MAX_STALE_S = 120.0
type Roots = tuple[Path | None, Path | None]

_lock = threading.Lock()
_refresh_tasks: dict[Roots, asyncio.Task[tuple[float, SyncMeasurements]]] = {}


async def _measure(roots: Roots) -> SyncMeasurements:
    engagement, enterprise = roots
    engagement_dirty = (
        await asyncio.to_thread(git_repository_state.has_uncommitted_changes, engagement) if engagement else False
    )
    engagement_upstream = await _standing(engagement)
    if enterprise is None:
        return SyncMeasurements(engagement_dirty=engagement_dirty, engagement_upstream=engagement_upstream)
    return SyncMeasurements(
        engagement_dirty=engagement_dirty,
        engagement_upstream=engagement_upstream,
        enterprise_upstream=await _standing(enterprise),
        enterprise_dirty=await asyncio.to_thread(git_repository_state.has_uncommitted_changes, enterprise),
        commits_ahead=await asyncio.to_thread(git_repository_state.commits_ahead_of_main, enterprise),
        review_url=await asyncio.to_thread(_review_url_while_pending, enterprise),
    )


async def _standing(root: Path | None) -> UpstreamStanding | None:
    """The clone's own branch against what it tracks: the one reading `arch-repair upgrade` reports too."""
    if root is None or not git_repository_state.is_repository_top_level(root):
        return None
    return await asyncio.to_thread(git_repository_state.standing_against_upstream, root)


def _review_url_while_pending(enterprise_root: Path) -> str | None:
    """Where the pending branch's pull request is opened, measured with the other repository probes."""
    state = enterprise_sync_state.load_cached(enterprise_root)
    if not state.is_pending() or not state.branch:
        return None
    return review_url_for(enterprise_root, branch=state.branch, base=UPSTREAM_BRANCH)


async def get_sync_status() -> dict[str, Any]:
    served = _served.current()
    engagement, enterprise = (served.root, served.enterprise_root) if served is not None else (None, None)
    measurements = await _cached_measurements((engagement, enterprise))
    return read_sync_status(
        measurements, has_engagement=engagement is not None,
        enterprise=enterprise_sync_state.load_cached(enterprise) if enterprise is not None else None,
        authorization=authorization_snapshot(), operation_intents=REST_MUTATION_MANIFEST,
    )


def _refresh_needed(task: asyncio.Task[tuple[float, SyncMeasurements]]) -> bool:
    return task.done() and (task.cancelled() or task.exception() is not None or task.result()[0] <= time.monotonic())


async def _cached_measurements(roots: Roots) -> SyncMeasurements:
    with _lock:
        task = _refresh_tasks.get(roots)
        if task is None or _refresh_needed(task):
            task = asyncio.create_task(_refresh_now(roots), name="sync-status-refresh")
            _refresh_tasks[roots] = task
        if task.done():
            return task.result()[1]
    # One cancelled request must not cancel the measurement being awaited by other requests.
    _, value = await asyncio.shield(task)
    return value


async def _refresh_now(roots: Roots) -> tuple[float, SyncMeasurements]:
    value = await _measure(roots)
    return time.monotonic() + _MAX_STALE_S, value


def invalidate_sync_status_cache(*, repo: Path | None = None) -> None:
    """Discard measurements for the changed repository, including any refresh still running."""
    with _lock:
        if repo is None:
            _refresh_tasks.clear()
        else:
            for roots in [roots for roots in _refresh_tasks if repo in roots]:
                del _refresh_tasks[roots]


def reset_sync_status_cache() -> None:
    """Reset process-local measurements for tests."""
    invalidate_sync_status_cache()
