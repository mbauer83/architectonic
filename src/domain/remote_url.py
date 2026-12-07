"""A git remote URL read once: the protocol a credential is supplied for, its host and repository path.

In the domain because two layers ask it: the git adapter, which supplies credentials and builds review
links from a remote, and the source-evidence block, which compares the repository an element cites with
the one a reader names. Both need the same answer to where the host ends and the path begins in the
URL and scp forms git accepts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

#: The protocols a credential is supplied for.
RemoteProtocol = Literal["ssh", "https"]

#: The URL schemes a credential is supplied for, by the protocol that supplies it.
_SCHEMES: dict[str, RemoteProtocol] = {"ssh": "ssh", "git+ssh": "ssh", "https": "https", "http": "https"}


@dataclass(frozen=True)
class RemoteUrl:
    """A remote URL read once: the protocol a credential is supplied for, the host, the repository path."""

    text: str
    protocol: RemoteProtocol
    host: str
    path: str


def read_remote_url(url: str) -> RemoteUrl | None:
    """*url* read as a remote reached over ssh or https, in URL form or scp form (`user@host:path`,
    `host-alias:path`); None for a local path (a drive letter is a one-letter "host"), `file://`, `git://`
    and the rest, which need no credential."""
    if "://" in url:
        parts = urlsplit(url)
        protocol = _SCHEMES.get(parts.scheme)
        return RemoteUrl(url, protocol, parts.hostname.lower(), parts.path) if protocol and parts.hostname else None
    head, colon, path = url.partition(":")
    host = head.rpartition("@")[2]
    if not colon or "/" in head or len(head) < 2 or not host:
        return None
    return RemoteUrl(url, "ssh", host.lower(), path)
