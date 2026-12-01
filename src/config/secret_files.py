"""A secret named by an environment variable, given either inline or as a file.

The convention is Docker's and Kubernetes': `NAME` carries the value, `NAME_FILE` the path of a file
that holds it (a mounted secret). The file form keeps the value out of the process environment, where
`docker inspect`, `/proc/<pid>/environ` and every child process can read it. When both are set the
inline value wins, which is how `ARCH_GIT_HTTPS_TOKEN` has always behaved.

A `NAME_FILE` that names a file which cannot be read, or which is empty, is refused rather than taken
for "no secret configured": an operator who mounted a secret and got the path wrong should hear so at
start, not find the backend running as though none were set.
"""

from __future__ import annotations

import os
from pathlib import Path

FILE_SUFFIX = "_FILE"


class SecretFileUnreadable(RuntimeError):
    """`NAME_FILE` is set, and the file it names cannot be read or holds nothing."""


def secret_file_variable(name: str) -> str:
    """The variable that names the file form of the secret *name*."""
    return f"{name}{FILE_SUFFIX}"


def read_secret_file(variable: str) -> str | None:
    """The secret in the file *variable* names, trailing whitespace stripped; ``None`` when unset."""
    path = os.environ.get(variable, "").strip()
    if not path:
        return None
    try:
        # `~` is expanded: a client configuration names a file in its user's home, and nothing between
        # that configuration and this process is a shell.
        value = Path(path).expanduser().read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise SecretFileUnreadable(
            f"{variable}={path} cannot be read ({type(exc).__name__}). Mount the secret at that path, "
            "readable by the user the process runs as, or unset the variable."
        ) from exc
    if not value:
        raise SecretFileUnreadable(f"{variable}={path} names an empty file.")
    return value


def secret_from_environment(name: str) -> str | None:
    """The secret *name*: its inline value, else the content of the file `NAME_FILE` names."""
    return os.environ.get(name) or read_secret_file(secret_file_variable(name))


def secret_given_once(name: str) -> str | None:
    """The secret *name*, from its file where `NAME_FILE` names one — and then never also inline.

    For a secret a deployment is meant to keep out of the environment. Where the file form is named, an
    inline value beside it is refused rather than preferred: a mounted secret and an inline one disagreeing
    is a misconfiguration, and taking the inline one would quietly put the secret back where `docker
    inspect` and every child process read it. Where no file is named, the inline value still serves a
    workstation or CI that has no file to mount.
    """
    variable = secret_file_variable(name)
    if os.environ.get(variable, "").strip() and os.environ.get(name):
        raise SecretFileUnreadable(
            f"{name} is set in the environment as well as {variable}. Unset {name}: the secret is read "
            f"from the file {variable} names, and only from there."
        )
    return secret_from_environment(name)
