"""The environment a git process is started with: an allow-list, never the backend's own environment.

A git process inherits what it is given, and so does everything git starts — a credential helper, an ssh
transport, a hook or a file-system monitor named by a repository's own configuration. The backend's
environment holds secrets that are nobody's business there (the assurance store's master password while it
is still given that way, an identity pepper's path). So git is given the variables it and its transports
need and nothing else: what locates programs and the user's configuration, locale and time zone, proxy and
certificate settings, the ssh agent, and the `GIT_*` and `ARCH_GIT_*` families — the second being how the
askpass helper is handed the git credential, which is git's to use.

It also carries the configuration that makes a repository's own configuration inert (`INERT_CONFIGURATION`):
no hook and no file-system monitor a repository names is run by a git process this product starts.

One function decides it, and every place that starts git passes its result as `env`;
`tests/architecture/test_git_runs_with_an_allow_listed_environment.py` holds them to it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

_ALLOWED_NAMES = frozenset({
    # locating programs, the user and their configuration
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "TEMP", "TMP",
    "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR",
    # locale and time
    "LANG", "LANGUAGE", "TZ",
    # transports
    "SSH_AUTH_SOCK", "SSH_AGENT_PID", "SSH_ASKPASS", "SSH_ASKPASS_REQUIRE", "DISPLAY",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE",
    # Windows: what a process needs to start at all
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
    "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
})
_ALLOWED_FAMILIES = ("GIT_", "LC_", "ARCH_GIT_")


def is_allowed_for_git(name: str) -> bool:
    return name in _ALLOWED_NAMES or name.startswith(_ALLOWED_FAMILIES)


#: Configuration every git process of this product runs under, whatever the repository it runs in says.
#:
#: A repository is content somebody else wrote, and its `.git/config` is part of it: an engagement attached
#: from a remote, or a directory an operator pointed the product at, can name a program as its file-system
#: monitor (`core.fsmonitor`) or keep hooks, and git runs either for a mere `git status`. So both are
#: turned off for every git process the product starts. The product needs neither: it never relied on a
#: hook, and the monitor is an optimisation for a human's working tree.
INERT_CONFIGURATION: tuple[tuple[str, str], ...] = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
)


def with_configuration(environment: Mapping[str, str], settings: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """`environment` with `settings` added as git configuration of the highest precedence.

    Through `GIT_CONFIG_COUNT` and its numbered keys and values, which git reads as if each had been given
    with `-c`: they outrank the repository's, the user's and the system's files, and apply to every git
    process git itself starts. Settings already given that way are kept and these are counted after them.
    """
    given = dict(environment)
    try:
        count = int(given.get("GIT_CONFIG_COUNT", "0"))
    except ValueError:
        count = 0
    already = {(given.get(f"GIT_CONFIG_KEY_{index}"), given.get(f"GIT_CONFIG_VALUE_{index}")) for index in range(count)}
    for key, value in settings:
        if (key, value) in already:
            continue  # an environment that went through here before: said once is enough
        given[f"GIT_CONFIG_KEY_{count}"] = key
        given[f"GIT_CONFIG_VALUE_{count}"] = value
        count += 1
    given["GIT_CONFIG_COUNT"] = str(count)
    return given


def git_process_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The allow-listed part of `base`, or of this process's environment where none is given, with the
    configuration that keeps a repository's own configuration from running anything."""
    source = os.environ if base is None else base
    allowed = {name: value for name, value in source.items() if is_allowed_for_git(name)}
    return with_configuration(allowed, INERT_CONFIGURATION)
