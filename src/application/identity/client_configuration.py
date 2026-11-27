"""Ready-made client configuration for a personal access token: what its owner pastes into a client.

Three forms: an MCP client that speaks HTTP, an MCP client that starts the stdio bridge, and a plain REST
call. None of them contains the token. The HTTP forms read it from the `ARCH_TOKEN` environment variable
and the bridge from a file only its owner can read, so a configuration file that ends up in a project
repository carries no credential.

Only the mounts the token can use are configured: `write` where it may write, the assurance mounts where
it reaches the assurance store.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.identity.token_scope import TokenScope

TOKEN_VARIABLE = "ARCH_TOKEN"
TOKEN_FILE_VARIABLE = "ARCH_TOKEN_FILE"
BACKEND_URL_VARIABLE = "ARCH_MCP_BACKEND_URL"
#: Where the snippets keep the token on its owner's machine.
TOKEN_FILE = "~/.config/architectonic/token"

#: Each mount: its address under the backend, the name a client lists it by, and the bridge command.
_MOUNTS: tuple[tuple[str, str, str], ...] = (
    ("read", "arch-repo-read", "arch-mcp-stdio-read"),
    ("write", "arch-repo-write", "arch-mcp-stdio-write"),
    ("assurance-read", "arch-assurance-read", "arch-mcp-stdio-assurance-read"),
    ("assurance-write", "arch-assurance-write", "arch-mcp-stdio-assurance-write"),
)


@dataclass(frozen=True, slots=True)
class Snippet:
    id: str
    title: str
    language: str
    text: str


def mcp_mount_url(origin: str, mount: str) -> str:
    """Where an MCP mount is reached. The one place the address is spelled, for when it gains the engagement."""
    return f"{origin}/mcp/{mount}"


def _usable(scope: TokenScope) -> tuple[tuple[str, str, str], ...]:
    def usable(mount: str) -> bool:
        return ("assurance" not in mount or scope.assurance) and ("write" not in mount or scope.write)

    return tuple(entry for entry in _MOUNTS if usable(entry[0]))


def _json(servers: Mapping[str, object]) -> str:
    return json.dumps({"mcpServers": servers}, indent=2)


def client_snippets(origin: str, scope: TokenScope) -> tuple[Snippet, ...]:
    """The configuration for a token of `scope` against the deployment at `origin`."""
    mounts = _usable(scope)
    over_http = {
        name: {
            "type": "http",
            "url": mcp_mount_url(origin, mount),
            "headers": {"Authorization": f"Bearer ${{{TOKEN_VARIABLE}}}"},
        }
        for mount, name, _command in mounts
    }
    through_the_bridge = {
        name: {"command": command, "env": {BACKEND_URL_VARIABLE: origin, TOKEN_FILE_VARIABLE: TOKEN_FILE}}
        for _mount, name, command in mounts
    }
    return (
        Snippet(
            "store-token", "Keep the token in a file only you can read", "sh",
            f"mkdir -p ~/.config/architectonic && (umask 077; cat > {TOKEN_FILE})\n"
            "# paste the token, press Enter, then Ctrl-D",
        ),
        Snippet("mcp-http", "MCP client over HTTP (reads the token from $ARCH_TOKEN)", "json", _json(over_http)),
        Snippet("mcp-stdio", "MCP client through the stdio bridge (reads the token file)", "json",
                _json(through_the_bridge)),
        Snippet(
            "rest", "REST", "sh",
            f'curl -sS -H "Authorization: Bearer ${TOKEN_VARIABLE}" {origin}/api/stats',
        ),
    )
