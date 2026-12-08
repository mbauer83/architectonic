"""The product skills, served over MCP by the skills extension (`io.modelcontextprotocol/skills`, Beta).

Written against the locked SDK's own extension interface (`mcp.server.extension`), which has no skills extension
yet: the extension contributes each skill file as a resource at `skill://<skill>/<file>`, read with the
specification's own `resources/read`, and binds the two methods the extension adds, `skills/list` and `skills/get`.
`resources/directory/read` is optional and not offered. When the SDK ships its provider, it replaces this class.

What a mount serves is decided by what the skill teaches, against the operation catalogue: a skill that names any
assurance tool is served on the assurance read mount, where a token needs the assurance scope as it does for those
tools; every other product skill on the architecture read mount. Contributor skills are never served
(`src.infrastructure.skills.catalog`).

Every entry is the skill's frontmatter as its `SKILL.md` states it, and a complete manifest of its files with the
`sha256:` digest and size of the bytes a read answers, computed once when the mount is built from the files the
deployment ships. Who may list and read them is decided per message by the mount's middleware
(`operation_server.decide_resource_reads`), as tools are.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import PurePosixPath
from typing import Any

from mcp.server.context import ServerRequestContext
from mcp.server.extension import Extension, MethodBinding, ResourceBinding
from mcp.server.mcpserver.resources import TextResource
from mcp.shared.exceptions import MCPError
from mcp_types import PaginatedRequestParams, RequestParams

from src.application.operations import CATALOG
from src.infrastructure.skills.catalog import SERVED_SKILLS, SKILL_FILE, Skill, read_skills

EXTENSION_ID = "io.modelcontextprotocol/skills"
SCHEME = "skill://"
#: JSON-RPC Invalid params: the specification's answer to a URI that names no served skill.
INVALID_PARAMS = -32602
#: The specification's per-skill limits; a skill above either is not guaranteed to load anywhere.
MAX_FILES = 512
MAX_BYTES = 16 * 1024 * 1024
#: How long a client may treat a listing or an entry as current. Skills change only with the deployment.
TTL_MS = 300_000
_MIME = {".md": "text/markdown", ".py": "text/x-python", ".json": "application/json", ".yaml": "application/yaml"}


class GetSkillParams(RequestParams):
    uri: str


def _assurance_tool_names() -> frozenset[str]:
    return frozenset(
        operation.tool_name for operation in CATALOG.by_id.values()
        if operation.tool_name is not None and operation.tool_name.startswith("assurance_")
    )


def names_an_assurance_tool(skill: Skill) -> bool:
    """Whether any file of the skill names a tool of the assurance mounts."""
    tools = _assurance_tool_names()
    return any(
        word in tools
        for entry in skill.files
        for word in re.findall(r"\bassurance_[a-z0-9_]+", entry.content.decode("utf-8", errors="replace"))
    )


def architecture_skills(skill: Skill) -> bool:
    return not names_an_assurance_tool(skill)


def skill_uri(skill: Skill, path: str = SKILL_FILE) -> str:
    return f"{SCHEME}{skill.name}/{path}"


def skill_entry(skill: Skill) -> dict[str, Any]:
    """The extension's `Skill` entry: frontmatter as written, and every file with its digest and size."""
    return {
        "uri": skill_uri(skill),
        "frontmatter": skill.frontmatter,
        "resources": [
            {"uri": skill_uri(skill, entry.path), "digest": entry.digest, "size": len(entry.content)}
            for entry in skill.files
        ],
    }


def _within_limits(skill: Skill) -> Skill:
    if len(skill.files) > MAX_FILES or sum(len(entry.content) for entry in skill.files) > MAX_BYTES:
        raise ValueError(f"skill {skill.name!r} exceeds the skills extension's per-skill limits")
    return skill


class Skills(Extension):
    """The skills extension for one mount: the product skills `selects` admits."""

    identifier = EXTENSION_ID

    def __init__(self, selects: Callable[[Skill], bool], skills: Sequence[Skill] | None = None) -> None:
        available = read_skills(SERVED_SKILLS) if skills is None else list(skills)
        self.skills: tuple[Skill, ...] = tuple(_within_limits(skill) for skill in available if selects(skill))
        self._by_uri = {skill_uri(skill): skill for skill in self.skills}

    def settings(self) -> dict[str, Any]:
        # An empty object: the extension, without the optional directory read.
        return {}

    def resources(self) -> Sequence[ResourceBinding]:
        return tuple(
            ResourceBinding(TextResource(
                uri=skill_uri(skill, entry.path),
                name=skill.name if entry.path == SKILL_FILE else f"{skill.name}/{entry.path}",
                description=skill.description if entry.path == SKILL_FILE else None,
                mime_type=_MIME.get(PurePosixPath(entry.path).suffix, "text/plain"),
                text=entry.content.decode("utf-8"),
            ))
            for skill in self.skills
            for entry in skill.files
        )

    def methods(self) -> Sequence[MethodBinding]:
        return (
            MethodBinding("skills/list", PaginatedRequestParams, self._list),
            MethodBinding("skills/get", GetSkillParams, self._get),
        )

    async def _list(self, _ctx: ServerRequestContext[Any, Any], _params: Any) -> dict[str, Any]:
        # A listing small enough to be one page: an entry is never split, and there are few skills.
        return {
            "resultType": "complete",
            "skills": [skill_entry(skill) for skill in self.skills],
            "ttlMs": TTL_MS,
            "cacheScope": "private",
        }

    async def _get(self, _ctx: ServerRequestContext[Any, Any], params: GetSkillParams) -> dict[str, Any]:
        skill = self._by_uri.get(params.uri)
        if skill is None:
            raise MCPError(INVALID_PARAMS, f"No skill is served at {params.uri!r}.")
        return {"resultType": "complete", "skill": skill_entry(skill), "ttlMs": TTL_MS, "cacheScope": "private"}
