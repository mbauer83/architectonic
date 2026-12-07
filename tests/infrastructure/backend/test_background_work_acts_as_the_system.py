"""Work the server starts itself acts as `SYSTEM`, bound where it starts.

Start-up, the filesystem watcher, the index refresh it schedules and the remote poll were started by no
request and ran as nobody. In a single-user process "nobody" falls back to the local user, and start-up
runs before a process serving accounts stops falling back: an account purged at start-up after its
retention was journalled as purged by `local-user`. Each entry point now binds the system principal.

`tests/architecture/test_background_work_runs_as_the_system.py` holds the register of entry points; these
tests run four of them.
"""

from __future__ import annotations

import argparse
import asyncio
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.application.access.acting import acting_principal, serve_accounts_only, serve_the_local_owner
from src.application.artifacts.visibility import VisibilityScope, reader_scope, writer_scope
from src.application.identity.accounts import disable_account, purge_deactivated
from src.domain.identity.principal import SYSTEM, Principal
from tests.support.identity_fixtures import NOW, account, identity_in

_TIMEOUT_S = 10
_DAY = 86400


def _as_seen() -> tuple[Principal, VisibilityScope, VisibilityScope]:
    return acting_principal(), reader_scope(), writer_scope()


def _is_the_system(seen: tuple[Principal, VisibilityScope, VisibilityScope]) -> bool:
    principal, reads, writes = seen
    return principal == SYSTEM and reads.is_unrestricted and writes.is_unrestricted


@pytest.fixture
def accounts_only() -> Iterator[None]:
    """A process that serves accounts: nothing acts for anybody unless a principal is bound."""
    serve_accounts_only()
    try:
        yield
    finally:
        serve_the_local_owner()


class TestStartUp:
    def _opened(self, monkeypatch: pytest.MonkeyPatch, open_access: Any) -> None:
        from src.infrastructure.backend import arch_backend

        monkeypatch.setattr(arch_backend, "open_configured_access", open_access)
        monkeypatch.setattr(arch_backend, "served_engagement_name", lambda root, start: "ENG-A")
        monkeypatch.setattr(arch_backend, "engagements_also_served", lambda also, serving, refuse: {})
        monkeypatch.setattr(arch_backend, "attached_engagements_to_serve", lambda access, serving, refuse: [])
        monkeypatch.setattr(arch_backend, "opened_at_start", lambda *args: [])
        monkeypatch.setattr(arch_backend, "_configure_server_state", lambda *args: None)
        arch_backend._open_what_is_served(
            argparse.Namespace(also_serve=[]), argparse.ArgumentParser(), Path("engagement"), None,
        )

    def test_opening_what_is_served_acts_as_the_system(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[tuple[Principal, VisibilityScope, VisibilityScope]] = []
        self._opened(monkeypatch, lambda refuse, root: seen.append(_as_seen()))
        assert len(seen) == 1 and _is_the_system(seen[0])

    def test_an_account_purged_at_start_up_is_journalled_as_purged_by_the_system(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        identity = identity_in(tmp_path)
        account(identity, "owner", administrator=True)
        ada = account(identity, "ada")
        disable_account(identity, ada.id, now=NOW)
        # What `open_access` does while start-up opens the identity store: purge what is past its retention.
        self._opened(monkeypatch, lambda refuse, root: purge_deactivated(identity, now=NOW + 91 * _DAY))

        purged = [entry for entry in identity.journal.entries() if entry.kind == "account-purged"]
        assert [entry.subject.get("by") for entry in purged] == [str(SYSTEM.id)]


@pytest.mark.usefixtures("accounts_only")
class TestTheIndexRefresh:
    def test_the_refresh_worker_acts_as_the_system(self) -> None:
        from src.infrastructure.mcp.artifact_mcp._background_refresh_queue import RefreshQueue, refresh_worker

        seen: list[tuple[Principal, VisibilityScope, VisibilityScope]] = []

        def refresh_now(_roots: list[Path]) -> Any:
            seen.append(_as_seen())

        queue = RefreshQueue(cond=threading.Condition(), pending_full=True)
        worker = threading.Thread(
            target=refresh_worker,
            args=([], queue, refresh_now, lambda *_: None, lambda: None, lambda *_, **__: None),
        )
        worker.start()
        worker.join(_TIMEOUT_S)
        assert len(seen) == 1 and _is_the_system(seen[0])


@pytest.mark.usefixtures("accounts_only")
class TestTheWatcher:
    def test_the_filesystem_watcher_acts_as_the_system(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        from src.infrastructure.mcp.artifact_mcp import watch_tools

        seen: list[tuple[Principal, VisibilityScope, VisibilityScope]] = []
        stop, looked = threading.Event(), threading.Event()

        def snapshot(_roots: list[Path]) -> dict[str, Any]:
            seen.append(_as_seen())
            stop.set()
            looked.set()
            return {}

        monkeypatch.setattr(watch_tools, "_roots_state_snapshot", snapshot)
        watcher = threading.Thread(target=watch_tools._watcher_loop, args=([tmp_path], 0.0, stop))
        watcher.start()
        assert looked.wait(_TIMEOUT_S)
        watcher.join(_TIMEOUT_S)
        assert len(seen) >= 1 and all(_is_the_system(one) for one in seen)


@pytest.mark.usefixtures("accounts_only")
class TestTheRemotePoll:
    def test_the_poll_loop_acts_as_the_system(self, tmp_path: Path) -> None:
        from src.infrastructure.git.git_sync import GitSyncManager, RepoSpec

        seen: list[tuple[Principal, VisibilityScope, VisibilityScope]] = []

        async def run() -> None:
            manager = GitSyncManager([RepoSpec(tmp_path, "engagement")], poll_interval_s=3600.0)
            polled = asyncio.Event()

            async def sync_engagement(_repo: Path) -> None:
                seen.append(_as_seen())
                polled.set()

            manager._sync_engagement = sync_engagement  # type: ignore[method-assign]
            task = asyncio.create_task(manager._poll_loop())
            await asyncio.wait_for(polled.wait(), _TIMEOUT_S)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        asyncio.run(run())
        assert len(seen) == 1 and _is_the_system(seen[0])
