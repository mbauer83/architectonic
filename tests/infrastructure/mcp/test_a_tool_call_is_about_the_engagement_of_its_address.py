"""An MCP tool call works in the engagement its connection's address names. [4b.1a, 4b.4]

The engagement is fixed by the address of the request a message arrives on. No tool chooses one: a
default root is the addressed engagement's, a root given as an argument is confined to it and to the
enterprise repository, and a session's messages do not carry an earlier request's engagement along.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from mcp.server.context import ServerRequestContext
from starlette.requests import Request

from src.application.addressed_engagement import addressed_engagement, addressing
from src.application.repository_confinement import LocationRefused
from src.domain.identity.principal import LOCAL_USER
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.backend.engagement_address import ENGAGEMENT_KEY
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.mcp.location_parameters import confined_arguments
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import _served


@pytest.fixture
def two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    for variable in ("ARCH_MCP_MODEL_REPO_ROOT", "ARCH_REPO_ROOT", "ARCH_ENTERPRISE_ROOT"):
        monkeypatch.delenv(variable, raising=False)
    enterprise = tmp_path / "enterprise-repository"
    roots = {name: tmp_path / "engagements" / name / "architecture-repository" for name in ("ENG-A", "ENG-B")}
    for root in (*roots.values(), enterprise):
        root.mkdir(parents=True)
    for name, root in roots.items():
        _served.serve(_served.ServedEngagement(name, None, root, enterprise), beside_the_others=True)  # type: ignore[arg-type]
    return roots | {"enterprise": enterprise}


class TestTheDefaultRoot:
    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_is_the_addressed_engagements(self, two: dict[str, Path]) -> None:
        with addressing("ENG-B"):
            assert context.default_engagement_repo_root() == two["ENG-B"]
            assert context.repo_root_from_preset("engagement") == two["ENG-B"]

    def test_is_the_addressed_engagements_whatever_the_process_was_told_in_its_environment(
        self, two: dict[str, Path], monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("ARCH_REPO_ROOT", str(two["ENG-A"]))

        with addressing("ENG-B"):
            assert context.default_engagement_repo_root() == two["ENG-B"]

    def test_is_none_where_several_are_served_and_none_was_addressed(self, two: dict[str, Path]) -> None:
        with pytest.raises(RuntimeError, match="no engagement"):
            context.default_engagement_repo_root()

    def test_is_none_for_an_engagement_this_backend_does_not_serve(self, two: dict[str, Path]) -> None:
        with addressing("ENG-Z"), pytest.raises(RuntimeError, match="no engagement"):
            context.default_engagement_repo_root()


class TestARootGivenAsAnArgument:
    def test_naming_the_addressed_engagement_or_the_enterprise_repository_is_taken(self, two: dict[str, Path]) -> None:
        with addressing("ENG-A"):
            own = confined_arguments("artifact_query_stats", {"repo_root": str(two["ENG-A"])})
            shared = confined_arguments("artifact_query_stats", {"repo_root": str(two["enterprise"])})

        assert (own["repo_root"], shared["repo_root"]) == (str(two["ENG-A"]), str(two["enterprise"]))

    def test_naming_another_served_engagement_is_refused(self, two: dict[str, Path]) -> None:
        with addressing("ENG-A"), pytest.raises(LocationRefused):
            confined_arguments("artifact_query_stats", {"repo_root": str(two["ENG-B"])})


def _message(engagement: str | None) -> Any:
    state = {PRINCIPAL_KEY: LOCAL_USER} | ({ENGAGEMENT_KEY: engagement} if engagement is not None else {})
    request = Request({"type": "http", "app": FastAPI(), "state": state, "headers": []})
    return ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": "artifact_query_stats", "arguments": {}}, request_id=1, request=request,
    )


class TestAMessageOfALongLivedSession:
    """A session's handler runs in a task its first request started, with what that request had bound."""

    @staticmethod
    def _handled_under(stale: str | None, message: Any) -> str | None:
        seen: list[str | None] = []

        async def the_tool(_ctx: Any) -> None:
            seen.append(addressed_engagement())

        async def run() -> None:
            with addressing(stale):
                await enforce_tool_access(message, the_tool)

        asyncio.run(run())
        return seen[0]

    def test_works_in_the_engagement_its_own_request_addressed(self, two: dict[str, Path]) -> None:
        assert self._handled_under("ENG-A", _message("ENG-B")) == "ENG-B"

    def test_works_in_none_where_its_own_request_addressed_none(self, two: dict[str, Path]) -> None:
        assert self._handled_under("ENG-A", _message(None)) is None


def test_no_tool_takes_the_engagement_as_an_argument() -> None:
    """[4b.4] A parameter by which a call could choose its engagement would be a second way to say what
    the address says. A repository root is not one: it is confined to the addressed engagement's."""
    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
    from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read, mcp_assurance_write

    parameters = {
        (tool.name, parameter)
        for server in (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
        for tool in server._tool_manager.list_tools()  # type: ignore[attr-defined]
        for parameter in (tool.parameters.get("properties") or {})
    }

    assert len(parameters) > 200, "the tools were not read"
    assert {(tool, parameter) for tool, parameter in parameters if "engagement" in parameter.lower()} == set()
