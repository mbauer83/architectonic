"""The sync status says how each clone stands against the branch it tracks, on REST and MCP alike.

Until 0.14.0 only `arch-repair upgrade` said a clone was ahead of or behind its remote, and an enterprise
clone this deployment only pulls refuses to synchronise while it is ahead. The status every surface already
reads is where that standing belongs: `upstream` on each repository, `null` where the branch tracks none.
"""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.response_shaping import omit_nulls
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend import sync_status_cache
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.sync.router import router as sync_router
from src.infrastructure.workspace.mutation_gate import get_workspace_gate
from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
from src.infrastructure.write.mutation_executor_registry import install_mutation_executor
from src.infrastructure.write.workspace_authorization import (
    WorkspaceAuthorizationSnapshots,
    persisted_sync_health,
)
from tests.support.api_app import build_api_app
from tests.support.git_workflow_fixtures import add_bare_origin, build_workflow_pair, git

pytest.importorskip("httpx")


@pytest.fixture()
def workspace(tmp_path: Path):
    from starlette.testclient import TestClient

    sync_status_cache.reset_sync_status_cache()
    engagement, enterprise = build_workflow_pair(tmp_path)
    repository = ArtifactRepository(shared_artifact_index([engagement]), scope=UNRESTRICTED)
    gui_state.init_state(repository, engagement, enterprise)
    install_mutation_executor(
        build_workspace_mutation_executor(
            WorkspaceAuthorizationSnapshots(
                engagement_root=engagement, enterprise_root=enterprise, admin_mode=False, read_only=False,
                gate=get_workspace_gate(), sync_health=persisted_sync_health(enterprise),
            )
        )
    )
    yield TestClient(build_api_app(sync_router)), engagement, enterprise, tmp_path
    sync_status_cache.reset_sync_status_cache()


def _status(client) -> dict:
    sync_status_cache.reset_sync_status_cache()
    response = client.get("/api/sync/status")
    assert response.status_code == 200, response.text
    return response.json()


def _commit_locally(root: Path, message: str) -> None:
    git(root, "commit", "--allow-empty", "-m", message)


def _publish_from_another_clone(origin: Path, tmp_path: Path) -> None:
    other = tmp_path / "another-clone"
    subprocess.run(["git", "clone", str(origin), str(other)], check=True, capture_output=True)
    git(other, "config", "user.email", "other@example.invalid")
    git(other, "config", "user.name", "Another Clone")
    git(other, "commit", "--allow-empty", "-m", "published elsewhere")
    git(other, "push", "origin", "main")


def test_an_enterprise_clone_with_unpublished_commits_is_said_to_be_ahead(workspace) -> None:
    client, _, enterprise, _ = workspace
    _commit_locally(enterprise, "never pushed")
    assert _status(client)["enterprise"]["upstream"] == {"upstream": "origin/main", "ahead": 1, "behind": 0}


def test_an_enterprise_clone_missing_what_its_remote_holds_is_said_to_be_behind(workspace) -> None:
    client, _, enterprise, tmp_path = workspace
    _publish_from_another_clone(tmp_path / "enterprise-origin.git", tmp_path)
    git(enterprise, "fetch", "origin")
    assert _status(client)["enterprise"]["upstream"] == {"upstream": "origin/main", "ahead": 0, "behind": 1}


def test_an_engagement_tracking_no_branch_has_no_standing(workspace) -> None:
    client, _, _, _ = workspace
    assert _status(client)["engagement"]["upstream"] is None


def test_an_engagement_clone_is_measured_against_its_own_remote(workspace) -> None:
    client, engagement, _, tmp_path = workspace
    add_bare_origin(engagement, tmp_path / "engagement-origin.git")
    _commit_locally(engagement, "not yet published")
    _commit_locally(engagement, "nor this")
    assert _status(client)["engagement"]["upstream"] == {"upstream": "origin/main", "ahead": 2, "behind": 0}


def test_mcp_tells_the_standing_rest_tells(workspace) -> None:
    client, _, enterprise, _ = workspace
    _commit_locally(enterprise, "never pushed")
    rest = _status(client)
    sync_status_cache.reset_sync_status_cache()
    mcp = asyncio.run(mcp_read._tool_manager._tools["artifact_query_sync_status"].fn())
    assert mcp["enterprise"]["upstream"] == rest["enterprise"]["upstream"]
    assert omit_nulls(mcp) == omit_nulls(rest)


def test_the_mcp_description_says_the_standing_is_told() -> None:
    description = mcp_read._tool_manager._tools["artifact_query_sync_status"].description
    assert "ahead" in description and "behind" in description
