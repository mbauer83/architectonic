"""A real backend that serves accounts, reached the three ways the token page's configuration describes
(acceptance 1.4, 1.4c, 1.5, 1.6, 1.8a).

Everything here crosses a process boundary: `arch-identity` creates the owner, a browser-like client logs
in and makes a token, and the generated snippets — unchanged except for the environment they read the token
from — connect an MCP client over HTTP, an MCP client through the stdio bridge, and a plain REST call.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from src.application.operations import CATALOG
from src.infrastructure.backend.backend_probe import probe_backend_identity
from tools.quality.fixture_backend import FixtureBackend, fixture_backend
from tools.quality.fixture_workspace import ENGAGEMENT, SECOND_ENTITY_NAME

pytestmark = pytest.mark.slow_walk

_PASSWORD = "seven grey herons at dawn"


def _create_owner(backend: FixtureBackend) -> None:
    password = backend.workspace.root / "secrets" / "owner-password"
    password.write_text(_PASSWORD)
    created = subprocess.run(
        [sys.executable, "-m", "src.infrastructure.cli.arch_identity", "init-administrator", "--login", "owner",
         "--password-file", str(password)],
        env=backend.env, capture_output=True, text=True, timeout=120, check=False,
    )
    assert created.returncode == 0, created.stderr


def _browser(backend: FixtureBackend) -> httpx.Client:
    client = httpx.Client(base_url=backend.base_url, headers={"X-Arch-Request": "1", "Origin": backend.base_url})
    logged_in = client.post("/api/access/session", json={"login": "owner", "password": _PASSWORD})
    assert logged_in.status_code == 200, logged_in.text
    return client


async def _tools_over_http(configuration: dict[str, Any], token: str) -> set[str]:
    headers = {
        name: value.replace("${ARCH_TOKEN}", token) for name, value in configuration["headers"].items()
    }
    async with create_mcp_http_client(headers=headers) as http_client:
        async with streamable_http_client(configuration["url"], http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return {tool.name for tool in (await session.list_tools()).tools}


async def _stats_through_the_bridge(configuration: dict[str, Any], token_file: Path) -> tuple[set[str], bool]:
    env = {
        **os.environ,
        **configuration["env"],
        "ARCH_TOKEN_FILE": str(token_file),
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
    }
    parameters = StdioServerParameters(command=configuration["command"], args=["--no-autostart"], env=env)
    async with stdio_client(parameters) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = {tool.name for tool in (await session.list_tools()).tools}
        called = await session.call_tool("artifact_query_stats", {})
        return tools, bool(called.is_error)


@pytest.mark.verifies("REQ@1796315253.x2Sg1yy")
def test_the_generated_configuration_connects_and_carries_no_token(tmp_path: Path) -> None:
    with fixture_backend(serving_accounts=True) as backend:
        assert httpx.get(f"{backend.base_url}/api/stats").status_code == 401
        _create_owner(backend)
        with contextlib.closing(_browser(backend)) as browser:

            made = browser.post("/api/access/tokens", json={"name": "walk", "write": True})
            assert made.status_code == 201, made.text
            token, token_id = made.json()["token"], made.json()["record"]["id"]
            snippets = {
                snippet["id"]: snippet["text"]
                for snippet in browser.get(f"/api/access/tokens/{token_id}/client-configuration").json()["snippets"]
            }
            assert all(token not in text for text in snippets.values())

            # REST: the snippet's own address and header, with the variable it names.
            address = re.search(r"https?://\S+", snippets["rest"])
            assert address is not None and "$ARCH_TOKEN" in snippets["rest"]
            assert httpx.get(address.group(0), headers={"Authorization": f"Bearer {token}"}).status_code == 200

            # MCP over HTTP.
            over_http = json.loads(snippets["mcp-http"])["mcpServers"]
            assert set(over_http) == {"arch-repo-read", "arch-repo-write"}
            read_tools = asyncio.run(_tools_over_http(over_http["arch-repo-read"], token))
            write_tools = asyncio.run(_tools_over_http(over_http["arch-repo-write"], token))
            assert "artifact_query_stats" in read_tools
            assert "artifact_create_entity" in write_tools
            administration = {
                name for name in read_tools | write_tools if CATALOG.by_tool[name].action == "administer"
            }
            assert administration == set(), "none is listed, though the token's owner owns the deployment"

            # MCP through the stdio bridge, token from a file.
            token_file = tmp_path / "token"
            token_file.write_text(token)
            token_file.chmod(0o600)
            bridged = json.loads(snippets["mcp-stdio"])["mcpServers"]["arch-repo-read"]
            tools, failed = asyncio.run(_stats_through_the_bridge(bridged, token_file))
            assert "artifact_query_stats" in tools and not failed

            # This project's own tools: the identity probe is answered for the token's bearer, and for
            # nobody else — which is "cannot confirm", never "ours".
            assert probe_backend_identity(backend.base_url) is None
            with pytest.MonkeyPatch.context() as patched:
                patched.setenv("ARCH_TOKEN_FILE", str(token_file))
                assert probe_backend_identity(backend.base_url) is not None

            # Revoked: each of the three is refused at its next request.
            assert browser.delete(f"/api/access/tokens/{token_id}").status_code == 204
            assert httpx.get(address.group(0), headers={"Authorization": f"Bearer {token}"}).status_code == 401
            with pytest.raises(BaseException):  # noqa: B017, PT011 - the client raises a group around a 401
                asyncio.run(_tools_over_http(over_http["arch-repo-read"], token))

            # The token's use was recorded with the address it came from.
            (record,) = browser.get("/api/access/tokens").json()["items"]
            assert record["last_address"] == "127.0.0.1" and record["revoked_at"] is not None


_SECOND = "ENG-SECOND"


async def _search_through_the_bridge(configuration: dict[str, Any], token_file: Path) -> tuple[bool, str]:
    """Whether a search for the second engagement's entity failed, and everything the answer said."""
    env = {
        **os.environ,
        **configuration["env"],
        "ARCH_TOKEN_FILE": str(token_file),
        "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
    }
    parameters = StdioServerParameters(command=configuration["command"], args=["--no-autostart"], env=env)
    async with stdio_client(parameters) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        called = await session.call_tool("artifact_query_search_artifacts", {"query": SECOND_ENTITY_NAME})
        return bool(called.is_error), " ".join(getattr(part, "text", "") for part in called.content)


def test_where_several_engagements_are_served_the_configuration_reaches_the_one_it_names(tmp_path: Path) -> None:
    """The bridge, configured exactly as the page says for a token of the second engagement, reads the
    second engagement. The same bridge pointed at the first — which the token does not name — is refused."""
    with fixture_backend(serving_accounts=True, second_engagement=_SECOND) as backend:
        _create_owner(backend)
        with contextlib.closing(_browser(backend)) as browser:
            made = browser.post("/api/access/tokens", json={"name": "second only", "engagements": [_SECOND]})
            assert made.status_code == 201, made.text
            token, token_id = made.json()["token"], made.json()["record"]["id"]
            configuration = browser.get(f"/api/access/tokens/{token_id}/client-configuration")
            assert configuration.status_code == 200, configuration.text
            snippets = {snippet["id"]: snippet["text"] for snippet in configuration.json()["snippets"]}

            bridged = json.loads(snippets["mcp-stdio"])["mcpServers"]
            assert set(bridged) == {f"arch-repo-read-{_SECOND}"}, "one engagement named, reading only"
            of_the_second = bridged[f"arch-repo-read-{_SECOND}"]
            assert of_the_second["env"]["ARCH_MCP_BACKEND_URL"] == f"{backend.base_url}/e/{_SECOND}"

            token_file = tmp_path / "token"
            token_file.write_text(token)
            token_file.chmod(0o600)
            failed, said = asyncio.run(_search_through_the_bridge(of_the_second, token_file))
            assert not failed and SECOND_ENTITY_NAME in said, said[:400]

            # Over HTTP as well, by the address the page gave.
            over_http = json.loads(snippets["mcp-http"])["mcpServers"][f"arch-repo-read-{_SECOND}"]
            assert over_http["url"] == f"{backend.base_url}/e/{_SECOND}/mcp/read"
            assert "artifact_query_stats" in asyncio.run(_tools_over_http(over_http, token))

            # The same bridge at the engagement the token does not name.
            at_the_first = {
                **of_the_second,
                "env": {**of_the_second["env"], "ARCH_MCP_BACKEND_URL": f"{backend.base_url}/e/{ENGAGEMENT}"},
            }
            try:
                refused, said_there = asyncio.run(_search_through_the_bridge(at_the_first, token_file))
            except BaseException as closed:  # noqa: BLE001 - the client raises a group around a 401
                refused, said_there = True, str(closed)
            assert refused and SECOND_ENTITY_NAME not in said_there, said_there[:400]
