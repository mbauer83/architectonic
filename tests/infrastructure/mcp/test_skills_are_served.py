"""The product skills are served over MCP by the skills extension, on the read mounts, each read decided.

A client lists the skills, gets one by its URI, and reads each file as a resource; what it is told about a file is
what the file is: the digest and size cover the bytes a read answers, and the entry's frontmatter is the one the
`SKILL.md` states. A skill naming an assurance tool is served on the assurance read mount only, and a mount
serving no skills refuses the methods rather than answering them undecided.
"""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import anyio
import pytest
from mcp import ClientSession
from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from mcp.shared.exceptions import MCPError
from mcp.shared.memory import create_client_server_memory_streams
from mcp_types import PaginatedRequestParams, Request, RequestParams, Result
from pydantic import ConfigDict

from src.application.access.authorization import Denied
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from src.infrastructure.mcp.skills_extension import EXTENSION_ID, INVALID_PARAMS, names_an_assurance_tool
from src.infrastructure.skills.catalog import CONTRIBUTOR_SKILLS, SERVED_SKILLS, read_skills


class _ListSkills(Request[PaginatedRequestParams | None, Literal["skills/list"]]):
    method: Literal["skills/list"] = "skills/list"
    params: PaginatedRequestParams | None = None


class _GetSkillParams(RequestParams):
    uri: str


class _GetSkill(Request[_GetSkillParams, Literal["skills/get"]]):
    method: Literal["skills/get"] = "skills/get"


class _Answer(Result):
    model_config = ConfigDict(extra="allow")


def _as_a_client(server: MCPServer, talk: Callable[[ClientSession], Awaitable[Any]]) -> Any:
    answered: dict[str, Any] = {}

    async def session() -> None:
        lowlevel = server._lowlevel_server  # noqa: SLF001
        async with create_client_server_memory_streams() as (client_streams, server_streams):
            async with anyio.create_task_group() as group:
                group.start_soon(
                    lambda: lowlevel.run(
                        server_streams[0], server_streams[1], lowlevel.create_initialization_options(),
                    ),
                )
                async with ClientSession(client_streams[0], client_streams[1]) as client:
                    await client.initialize()
                    answered["value"] = await talk(client)
                group.cancel_scope.cancel()

    anyio.run(session)
    return answered["value"]


async def _listing(client: ClientSession) -> dict[str, Any]:
    return (await client.send_request(_ListSkills(), _Answer)).model_dump(by_alias=True)


def _served(server: MCPServer) -> dict[str, dict[str, Any]]:
    listing = _as_a_client(server, _listing)
    assert listing["ttlMs"] > 0 and listing["cacheScope"] == "private"
    return {entry["frontmatter"]["name"]: entry for entry in listing["skills"]}


def test_the_read_mounts_declare_the_extension_and_the_write_mounts_do_not() -> None:
    assert EXTENSION_ID in mcp_read._lowlevel_server.extensions  # noqa: SLF001
    assert EXTENSION_ID in mcp_assurance_read._lowlevel_server.extensions  # noqa: SLF001
    assert EXTENSION_ID not in mcp_write._lowlevel_server.extensions  # noqa: SLF001


def test_every_product_skill_is_served_on_exactly_one_read_mount_and_no_contributor_skill_is() -> None:
    architecture, assurance = _served(mcp_read), _served(mcp_assurance_read)
    product = {skill.name: skill for skill in read_skills(SERVED_SKILLS)}

    assert architecture.keys() | assurance.keys() == product.keys()
    assert not architecture.keys() & assurance.keys()
    assert all(names_an_assurance_tool(product[name]) for name in assurance)
    assert not any(names_an_assurance_tool(product[name]) for name in architecture)
    assert not {skill.name for skill in read_skills(CONTRIBUTOR_SKILLS)} & (architecture.keys() | assurance.keys())


@pytest.mark.parametrize("server", [mcp_read, mcp_assurance_read], ids=["read", "assurance-read"])
def test_each_file_reads_as_its_digest_and_size_say_and_the_frontmatter_is_the_files(server: MCPServer) -> None:
    served = _served(server)
    assert served, "this mount serves no skill: the check reads nothing"

    async def read_all(client: ClientSession) -> dict[str, bytes]:
        contents = {}
        for entry in served.values():
            for resource in entry["resources"]:
                result = await client.read_resource(resource["uri"])
                contents[resource["uri"]] = result.contents[0].text.encode("utf-8")  # type: ignore[union-attr]
        return contents

    contents = _as_a_client(server, read_all)
    for name, entry in served.items():
        assert entry["uri"] == f"skill://{name}/SKILL.md"
        listed = {resource["uri"] for resource in entry["resources"]}
        on_disk = {f"skill://{name}/{path.relative_to(SERVED_SKILLS / name).as_posix()}"
                   for path in (SERVED_SKILLS / name).rglob("*")
                   if path.is_file() and "__pycache__" not in path.parts}
        assert listed == on_disk, "the manifest is complete"
        for resource in entry["resources"]:
            data = contents[resource["uri"]]
            assert resource["digest"] == f"sha256:{hashlib.sha256(data).hexdigest()}"
            assert resource["size"] == len(data)
        assert entry["frontmatter"] == parse_frontmatter(contents[entry["uri"]].decode("utf-8"))


def test_a_skill_is_got_by_its_uri_and_an_unknown_uri_is_invalid_params() -> None:
    served = _served(mcp_read)
    name, entry = next(iter(served.items()))

    async def get(client: ClientSession) -> tuple[dict[str, Any], MCPError]:
        got = await client.send_request(_GetSkill(params=_GetSkillParams(uri=entry["uri"])), _Answer)
        with pytest.raises(MCPError) as unknown:
            await client.send_request(_GetSkill(params=_GetSkillParams(uri="skill://no-such-skill/SKILL.md")), _Answer)
        return got.model_dump(by_alias=True), unknown.value

    got, unknown = _as_a_client(mcp_read, get)

    assert got["skill"] == entry
    assert unknown.error.code == INVALID_PARAMS


def test_a_mount_serving_no_skills_refuses_the_methods() -> None:
    async def try_listing(client: ClientSession) -> MCPError:
        with pytest.raises(MCPError) as refused:
            await _listing(client)
        return refused.value

    refused = _as_a_client(mcp_write, try_listing)

    assert refused.error.data["code"] == "forbidden"  # type: ignore[index]


def test_a_principal_refused_the_read_is_refused_the_listing_and_every_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The regression the middleware once had: every method but `tools/*` passed through undecided."""
    from src.infrastructure.identity import runtime

    access = runtime.single_user_access()
    asked: list[str] = []

    def refuse(_principal: object, operation: Any, _resource: object) -> Denied:
        asked.append(operation.operation_id)
        return Denied("forbidden", "Not for you.")

    monkeypatch.setattr(type(access), "decide", lambda self, *args: refuse(*args))

    async def try_both(client: ClientSession) -> list[int]:
        codes = []
        for attempt in (
            lambda: client.send_request(_ListSkills(), _Answer),
            lambda: client.read_resource("skill://architectonic-orient/SKILL.md"),
        ):
            with pytest.raises(MCPError) as refused:
                await attempt()
            codes.append(refused.value.error.code)
        return codes

    codes = _as_a_client(mcp_read, try_both)

    assert codes and all(code == -32001 for code in codes)
    assert asked == ["skills_read", "skills_read"]
