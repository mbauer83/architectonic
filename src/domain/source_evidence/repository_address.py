"""Whether two repository addresses name one repository: the one comparison the by-path read makes.

An element cites `https://github.com/acme/shop.git`; a reader asks about `git@github.com:acme/shop`.
Both name one repository. The comparison ignores what does not identify it — the scheme and login
(`https://`, `ssh://git@`, the scp form), a host's letter case, a `.git` suffix and a trailing `/` —
and keeps the repository path's case, which a host may treat as significant.

A remote in a form git reaches over ssh or https is read by `src.domain.remote_url`; any other
address (a local path, `file://`, `git://`) is compared by its host and path where it has a scheme,
else as written, after the same suffixes are taken off.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from src.domain.remote_url import read_remote_url

_GIT_SUFFIX = ".git"


def _repository_path(path: str) -> str:
    return path.strip().strip("/").removesuffix(_GIT_SUFFIX).rstrip("/")


def repository_key(address: str) -> str:
    """What identifies the repository *address* names, for comparison and nothing else."""
    stated = address.strip()
    remote = read_remote_url(stated)
    if remote is not None:
        return f"{remote.host}/{_repository_path(remote.path)}"
    if "://" in stated:
        parts = urlsplit(stated)
        return f"{(parts.hostname or '').lower()}/{_repository_path(parts.path)}"
    return _repository_path(stated)


def same_repository(left: str, right: str) -> bool:
    """Whether *left* and *right* name one repository."""
    return repository_key(left) == repository_key(right)
