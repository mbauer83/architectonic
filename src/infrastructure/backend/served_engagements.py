"""Serving an engagement in this process — at start, and while it runs when one is attached or detached.

One place does what serving an engagement takes: register it (`rest.routers._served`), load its document
schemata, give the write executor its authorization snapshot, and watch its files. Start-up serves each
engagement through it, and so does an attach, so an engagement attached at run time is served as one
named at start is.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from src.application.artifacts.document_schema import load_document_schemata
from src.application.artifacts.query import ArtifactRepository
from src.infrastructure.mcp.artifact_mcp.context import RepoScope
from src.infrastructure.mcp.artifact_mcp.watch_tools import auto_start_default_watcher, stop_default_watcher
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.mutation_gate import get_workspace_gate
from src.infrastructure.write.workspace_authorization import WorkspaceAuthorizationSnapshots, persisted_sync_health


@dataclass(frozen=True, slots=True)
class ServingConditions:
    """What every engagement of this process is served under."""

    enterprise_root: Path | None
    admin_mode: bool


_lock = threading.Lock()
_snapshots: dict[str, WorkspaceAuthorizationSnapshots] = {}


def start_serving(
    name: str, repo: ArtifactRepository, root: Path, conditions: ServingConditions, *, read_only: bool,
    watched: bool = True,
) -> None:
    """Serve the opened repository as the engagement `name`, beside those served already."""
    enterprise = conditions.enterprise_root
    health = {"sync_health": persisted_sync_health(enterprise)} if enterprise is not None else {}
    snapshot = WorkspaceAuthorizationSnapshots(
        engagement_root=root, enterprise_root=enterprise, admin_mode=conditions.admin_mode,
        read_only=read_only, gate=get_workspace_gate(), **health,
    )
    load_document_schemata(root)
    with _lock:
        _snapshots[name] = snapshot
    _served.serve(
        _served.ServedEngagement(name, repo, root, enterprise, conditions.admin_mode, read_only),
        beside_the_others=True,
    )
    if watched:
        _watch(root, enterprise, start=True)


def stop_serving(name: str) -> _served.ServedEngagement | None:
    """Stop serving `name`: no request reaches it from now on, and its files are no longer watched."""
    withdrawn = _served.withdraw(name)
    with _lock:
        _snapshots.pop(name, None)
    if withdrawn is not None:
        _watch(withdrawn.root, withdrawn.enterprise_root, start=False)
    return withdrawn


def stop_serving_everything() -> None:
    _served.serve_none()
    with _lock:
        _snapshots.clear()


def of_the_addressed_engagement() -> WorkspaceAuthorizationSnapshots | None:
    """The authorization snapshot of the engagement the current unit of work is about."""
    served = _served.current()
    with _lock:
        return _snapshots.get(served.name) if served is not None else None


def _watch(root: Path, enterprise: Path | None, *, start: bool) -> None:
    enterprise_root = str(enterprise) if enterprise is not None else None
    scope: RepoScope = "both" if enterprise is not None else "engagement"
    if start:
        auto_start_default_watcher(repo_root=str(root), enterprise_root=enterprise_root, repo_scope=scope)
    else:
        stop_default_watcher(repo_root=str(root), enterprise_root=enterprise_root, repo_scope=scope)
