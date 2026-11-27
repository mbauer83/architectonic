"""The environment a git process is started with: an allow-list, never the backend's own environment.

A git process inherits what it is given, and so does everything git starts — a credential helper, an ssh
transport, a hook or a file-system monitor named by a repository's own configuration. The backend's
environment holds secrets that are nobody's business there (the assurance store's master password while it
is still given that way, an identity pepper's path). So git is given the variables it and its transports
need and nothing else: what locates programs and the user's configuration, locale and time zone, proxy and
certificate settings, the ssh agent, and the `GIT_*` and `ARCH_GIT_*` families — the second being how the
askpass helper is handed the git credential, which is git's to use.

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


def git_process_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The allow-listed part of `base`, or of this process's environment where none is given."""
    source = os.environ if base is None else base
    return {name: value for name, value in source.items() if is_allowed_for_git(name)}
