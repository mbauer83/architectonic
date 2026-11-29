"""Ready-made client configuration for a personal access token: what its owner pastes into a client.

Three forms: an MCP client that speaks HTTP, an MCP client that starts the stdio bridge, and a plain REST
call. None of them contains the token. The HTTP forms read it from the `ARCH_TOKEN` environment variable
and the bridge from a file only its owner can read, so a configuration file that ends up in a project
repository carries no credential.

Only the mounts the token can use are configured: `write` where it may write, the assurance mounts where
it reaches the assurance store.

A deployment that serves several engagements reaches each at an address of its own, and a connection
works in the engagement its address names. There the configuration has one set of servers for each
engagement the token names, called by the engagement, and the assurance mounts only under the engagement
the assurance store belongs to.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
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


@dataclass(frozen=True, slots=True)
class EngagementAddress:
    """One engagement of a deployment that serves several: its name, where its addresses begin, and
    whether the assurance store is reached under it."""

    name: str
    base: str
    assurance: bool = False


def mcp_mount_url(base: str, mount: str) -> str:
    """Where an MCP mount is reached, below the deployment's origin or an engagement's address."""
    return f"{base}/mcp/{mount}"


def _usable(scope: TokenScope) -> tuple[tuple[str, str, str], ...]:
    def usable(mount: str) -> bool:
        return ("assurance" not in mount or scope.assurance) and ("write" not in mount or scope.write)

    return tuple(entry for entry in _MOUNTS if usable(entry[0]))


def _json(servers: Mapping[str, object]) -> str:
    return json.dumps({"mcpServers": servers}, indent=2)


def _servers(
    origin: str, scope: TokenScope, engagements: Sequence[EngagementAddress] | None,
) -> tuple[tuple[str, str, str, str], ...]:
    """Each server to configure: the name a client lists it by, its mount, the bridge command, and the
    address its mounts lie below."""
    if engagements is None:
        return tuple((name, mount, command, origin) for mount, name, command in _usable(scope))
    return tuple(
        (f"{name}-{engagement.name}", mount, command, engagement.base)
        for engagement in engagements
        for mount, name, command in _usable(scope)
        if "assurance" not in mount or engagement.assurance
    )


def client_snippets(
    origin: str, scope: TokenScope, *, engagements: Sequence[EngagementAddress] | None = None,
) -> tuple[Snippet, ...]:
    """The configuration for a token of `scope` against the deployment at `origin`.

    `engagements` is None where the deployment serves one engagement, which is then reached at the
    origin itself; otherwise it holds the engagements the token names that are served, each with its own
    address — and where that is none of them, no server is configured.
    """
    servers = _servers(origin, scope, engagements)
    over_http = {
        name: {
            "type": "http",
            "url": mcp_mount_url(base, mount),
            "headers": {"Authorization": f"Bearer ${{{TOKEN_VARIABLE}}}"},
        }
        for name, mount, _command, base in servers
    }
    through_the_bridge = {
        name: {"command": command, "env": {BACKEND_URL_VARIABLE: base, TOKEN_FILE_VARIABLE: TOKEN_FILE}}
        for name, _mount, command, base in servers
    }
    rest = engagements[0].base if engagements else origin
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
            f'curl -sS -H "Authorization: Bearer ${TOKEN_VARIABLE}" {rest}/api/stats',
        ),
    )
