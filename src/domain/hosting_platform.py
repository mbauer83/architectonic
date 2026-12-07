"""Which hosting platform a repository address names, and the web pages it serves for one.

GitHub, GitLab and Azure DevOps each serve a repository's pages at addresses built from the address it is
cloned from, in its ssh or https form. Two questions are asked of that: where a pushed branch's
pull-request page is (`src.infrastructure.git.review_link`), and where a cited file is shown
(`file_page`, for source evidence). The platform is recognised here once, for both.

Nothing is guessed: an unknown host gets nothing, because a wrong link is worse than none. GitLab is
recognised at gitlab.com only; a self-hosted GitLab, GitHub Enterprise or Azure DevOps Server lives at a
host name that does not say which platform it runs. An ssh host alias (`github.com-personal`) names a
known host only through whatever resolves it, which the caller supplies.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote, urlencode

from src.domain.remote_url import read_remote_url
from src.domain.source_evidence.cited_path import CitedPath

#: Resolves an ssh host alias to the host it names, or None when nothing resolves it.
HostResolver = Callable[[str], str | None]

Platform = Literal["github", "gitlab", "azure"]

_GITHUB = "github.com"
_GITLAB = "gitlab.com"
_AZURE_HOSTS = ("dev.azure.com", "ssh.dev.azure.com")
_AZURE_LEGACY_SUFFIX = ".visualstudio.com"
_KNOWN_HOSTS = (_GITHUB, _GITLAB, *_AZURE_HOSTS)
#: The revision a page shows when no revision is cited: the repository's default branch.
_DEFAULT_REVISION = "HEAD"


@dataclass(frozen=True)
class HostedRepository:
    """A repository on a recognised platform, by the names its web pages are addressed with.

    `names` is `(owner, repository)` on GitHub, the namespace path and the repository on GitLab, and
    `(organisation, project, repository)` on Azure DevOps.
    """

    platform: Platform
    names: tuple[str, ...]

    @property
    def home_page(self) -> str:
        if self.platform == "github":
            return f"https://github.com/{'/'.join(self.names)}"
        if self.platform == "gitlab":
            return f"https://gitlab.com/{'/'.join(self.names)}"
        organisation, project, repository = self.names
        return f"https://dev.azure.com/{organisation}/{project}/_git/{repository}"


def _is_known(host: str) -> bool:
    return host in _KNOWN_HOSTS or host.endswith(_AZURE_LEGACY_SUFFIX)


def _azure_project(host: str, segments: list[str]) -> tuple[str, str, str] | None:
    """(organisation, project, repository) from an Azure DevOps remote, in any of its forms."""
    if host == "ssh.dev.azure.com" and len(segments) == 4 and segments[0] == "v3":
        return segments[1], segments[2], segments[3]
    if host == "dev.azure.com" and len(segments) == 4 and segments[2] == "_git":
        return segments[0], segments[1], segments[3]
    if host.endswith(_AZURE_LEGACY_SUFFIX):
        organisation = host.removesuffix(_AZURE_LEGACY_SUFFIX)
        if organisation == "vs-ssh" and len(segments) == 4 and segments[0] == "v3":
            return segments[1], segments[2], segments[3]
        if len(segments) == 3 and segments[1] == "_git":
            return organisation, segments[0], segments[2]
        if len(segments) == 4 and segments[2] == "_git" and segments[0] == "DefaultCollection":
            return organisation, segments[1], segments[3]
    return None


def hosted_repository(address: str, *, resolve_host: HostResolver | None = None) -> HostedRepository | None:
    """The recognised platform repository *address* names, or None.

    An ssh host that is not a known host is looked up through *resolve_host*; without one, it is unknown.
    """
    located = read_remote_url(address.strip())
    if located is None:
        return None
    host = located.host
    if not _is_known(host):
        resolved = resolve_host(host) if resolve_host is not None and located.protocol == "ssh" else None
        if resolved is None or not _is_known(resolved):
            return None
        host = resolved
    segments = [segment for segment in located.path.strip("/").removesuffix(".git").split("/") if segment]
    if host == _GITHUB and len(segments) == 2:
        return HostedRepository("github", tuple(segments))
    if host == _GITLAB and len(segments) >= 2:
        return HostedRepository("gitlab", tuple(segments))
    azure = _azure_project(host, segments)
    return HostedRepository("azure", azure) if azure is not None else None


def pull_request_page(hosted: HostedRepository, *, branch: str, base: str) -> str:
    """The page that opens a pull (merge) request from *branch* against *base*."""
    if hosted.platform == "github":
        return f"{hosted.home_page}/compare/{quote(base, safe='')}...{quote(branch, safe='')}?expand=1"
    if hosted.platform == "gitlab":
        query = urlencode({"merge_request[source_branch]": branch, "merge_request[target_branch]": base})
        return f"{hosted.home_page}/-/merge_requests/new?{query}"
    return f"{hosted.home_page}/pullrequestcreate?{urlencode({'sourceRef': branch, 'targetRef': base})}"


def file_page(hosted: HostedRepository, cited: CitedPath, *, revision: str | None) -> str:
    """The page showing *cited* at *revision* — the default branch when no revision is cited."""
    at = revision or _DEFAULT_REVISION
    path = quote(cited.path)
    lines = cited.lines
    if hosted.platform == "azure":
        query: dict[str, str] = {"path": f"/{cited.path}"}
        if revision:
            query["version"] = f"GC{revision}"
        if lines is not None:
            query |= {"line": str(lines.first), "lineEnd": str(lines.last), "lineStartColumn": "1",
                      "lineEndColumn": "1"}
        return f"{hosted.home_page}?{urlencode(query)}"
    view = "tree" if cited.is_directory else "blob"
    separator = "/-/" if hosted.platform == "gitlab" else "/"
    page = f"{hosted.home_page}{separator}{view}/{quote(at, safe='')}/{path}"
    if lines is None:
        return page
    if hosted.platform == "github":
        return f"{page}#L{lines.first}" + (f"-L{lines.last}" if lines.last != lines.first else "")
    return f"{page}#L{lines.first}" + (f"-{lines.last}" if lines.last != lines.first else "")
