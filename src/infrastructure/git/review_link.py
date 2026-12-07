"""The address of a platform's "open a pull request" page for a pushed branch.

GitHub, GitLab and Azure DevOps each have a page that opens a pull (merge) request from a branch
against a base. Its address is built from the remote URL the branch was pushed to, in its ssh or
https form. Nothing is guessed: an unknown platform, or an ssh host alias that `~/.ssh/config` does
not resolve to a known host, gets no link, because a wrong link is worse than none.

GitLab is recognised at gitlab.com only. A self-hosted GitLab, GitHub Enterprise or Azure DevOps
Server lives at a host name that does not say which platform it runs.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.domain.hosting_platform import HostResolver, hosted_repository, pull_request_page
from src.infrastructure.git.git_auth import remote_urls
from src.infrastructure.git.git_repository_state import UPSTREAM_BRANCH


def new_pull_request_url(
    remote_url: str, *, branch: str, base: str, resolve_host: HostResolver | None = None
) -> str | None:
    """The new-pull-request page for `branch` against `base` on the platform `remote_url` names.

    `resolve_host` maps an ssh host alias (`github.com-personal`) to the host it stands for; the
    default asks ssh, reading only `~/.ssh/config`. None for an unknown platform or alias.
    """
    hosted = hosted_repository(remote_url, resolve_host=resolve_host or resolve_ssh_host_alias)
    return pull_request_page(hosted, branch=branch, base=base) if hosted is not None else None


def review_url_for(repo: Path, *, branch: str, base: str = UPSTREAM_BRANCH) -> str | None:
    """The new-pull-request page for `branch` as `repo` pushes it (the push URL, else the fetch URL), against
    the branch the enterprise repository's reviews merge into unless *base* says otherwise."""
    urls = remote_urls(repo).pushed_to
    return new_pull_request_url(urls[-1], branch=branch, base=base) if urls else None


def resolve_ssh_host_alias(alias: str, *, config: Path | None = None) -> str | None:
    """The `HostName` `~/.ssh/config` gives `alias`, or None when it gives none.

    Asked of ssh (`ssh -G`), which owns the reading of its configuration, with only the user's file
    (`-F`) so a system-wide default cannot stand in for an entry the user wrote. ssh reports an
    unknown alias as its own host name, which is read as "not resolved".
    """
    source = config if config is not None else Path.home() / ".ssh" / "config"
    if not source.is_file():
        return None
    try:
        result = subprocess.run(
            ["ssh", "-G", "-F", str(source), alias],
            capture_output=True,
            text=True,
            timeout=5,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "hostname":
            hostname = value.strip().lower()
            return hostname if hostname and hostname != alias.lower() else None
    return None
