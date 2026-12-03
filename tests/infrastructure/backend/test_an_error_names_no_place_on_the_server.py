"""An error told to a caller names no place on the server's disk (EVAL P2 item 15).

Old behaviour: many raise sites hand on an exception's own sentence, and the envelope told it as written. A
writer who asked to remove a diagram that is not there was told the engagement repository's absolute path
("not found in repo '/srv/…/architecture-repository'"); git's own words reached the caller the same way. The
envelope (REST) and the call boundary (MCP) are the places every such sentence passes, and each now tells it
through `server_locations`: a served repository by its tier, any other path by a placeholder, and this
application's own routes as written.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from mcp.server.context import ServerRequestContext
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolRequestParams, TextContent

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.server_locations import ELSEWHERE
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp.call_tool_normalizer import install_call_tool_normalizer
from src.infrastructure.mcp.execution_failure import failure
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account
from tests.support.scoped_corpus import two_group_repository


@pytest.fixture
def root(tmp_path: Path) -> Path:
    served_root = two_group_repository(tmp_path, ENGAGEMENT)
    state.init_state(ArtifactRepository(shared_artifact_index(served_root), scope=UNRESTRICTED), served_root, None)
    return served_root


def _logged_in_writer(served: ServedAccounts) -> Any:
    account(served.identity, "ada")
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200
    return browser


class TestOverRest:
    def test_a_refusal_that_quoted_the_repository_names_it_by_its_tier(self, tmp_path: Path, root: Path) -> None:
        served = serving_accounts(tmp_path / "accounts")
        browser = _logged_in_writer(served)

        refused = browser.delete("/api/diagrams/DIA@1.missing?dry_run=false", headers=served.page_headers)

        assert refused.status_code == 400
        message = refused.json()["detail"]["message"]
        assert str(tmp_path) not in refused.text
        assert "DIA@1.missing" in message and "'engagement'" in message


def _invoke(server: MCPServer, tool_name: str) -> Any:
    entry = server._lowlevel_server.get_request_handler("tools/call")
    params = CallToolRequestParams(name=tool_name, arguments={})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None, method="tools/call", params=params, request_id=1,
    )
    return asyncio.run(entry.handler(context, params))


def _text(result: Any) -> str:
    return next(c.text for c in result.content if isinstance(c, TextContent))


def _server(root: Path) -> MCPServer:
    server = MCPServer(name="test-error-locations")

    @server.tool(name="refuses")
    def refuses() -> dict:
        raise ValueError(f"Diagram 'DIA@1.x' not found in repo '{root}'; see /etc/arch/settings.yaml.")

    @server.tool(name="answers_an_error")
    def answers_an_error() -> dict:
        return failure("conflict", "", f"fatal: Unable to create '{root}/.git/index.lock': File exists.")

    install_call_tool_normalizer(server)
    return server


class TestOverMcp:
    def test_a_refusal_names_the_repository_by_its_tier_and_nothing_else_on_disk(self, root: Path) -> None:
        told = _text(_invoke(_server(root), "refuses"))

        assert str(root) not in told and "/etc/arch" not in told
        assert told == f"Diagram 'DIA@1.x' not found in repo 'engagement'; see {ELSEWHERE}."

    def test_an_in_band_refusal_is_told_the_same_way(self, root: Path) -> None:
        told = _text(_invoke(_server(root), "answers_an_error"))

        assert str(root) not in told
        assert "engagement/.git/index.lock" in told

    def test_a_crash_tells_nothing_of_its_own_text(self, root: Path) -> None:
        # A failure outside any tool, where no refusal translation applies: the step that confines locations.
        with mock.patch(
            "src.infrastructure.mcp.call_tool_normalizer.confined_arguments",
            side_effect=OSError(f"[Errno 13] Permission denied: '{root}/model'"),
        ):
            told = _text(_invoke(_server(root), "refuses"))

        assert str(root) not in told and "Errno" not in told
        assert told.startswith("Error executing tool refuses")


def test_a_route_named_in_a_refusal_is_kept_as_written(root: Path) -> None:
    from src.infrastructure.rest.routers._served import without_server_locations

    told = without_server_locations(f"No candidate in {root}; candidate_list (GET /api/candidates) lists them.")

    assert told == "No candidate in engagement; candidate_list (GET /api/candidates) lists them."
