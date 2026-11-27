"""The identity this server acts as: the author of its commits and the recorder of its judgements.

There is no principal yet, so whatever the server records as having been done by someone — a commit,
an FMEA factor judgement, a VEX assessment — is attributed to this configured identity, never to a
name a request supplies. When a principal exists it takes this role, and this stays the committer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_DEFAULT_SERVICE_NAME = "Architecture Repository Service"
_DEFAULT_SERVICE_EMAIL = "arch-service@localhost"


@dataclass(frozen=True)
class GitIdentity:
    name: str
    email: str

    @property
    def attribution(self) -> str:
        """The identity as one line, the way git prints an author: `Name <email>`."""
        return f"{self.name} <{self.email}>"


def load_service_git_identity() -> GitIdentity:
    """Load the non-interactive service identity (`ARCH_GIT_AUTHOR_NAME`, `ARCH_GIT_AUTHOR_EMAIL`)."""
    return GitIdentity(
        name=os.getenv("ARCH_GIT_AUTHOR_NAME", "").strip() or _DEFAULT_SERVICE_NAME,
        email=os.getenv("ARCH_GIT_AUTHOR_EMAIL", "").strip() or _DEFAULT_SERVICE_EMAIL,
    )


#: Names the private key the service signs its commits with. Unset, commits are not signed by the service.
ENV_SIGNING_KEY_FILE = "ARCH_GIT_SIGNING_KEY_FILE"


class SigningKeyUnusable(RuntimeError):
    """Signing is configured and the key cannot be used; the message names the variable and the file."""


def service_signing_key() -> Path | None:
    """The SSH private key the service signs commits with, or None where signing is not configured.

    A configured key that is not a readable file is refused, not ignored: a deployment that asked for
    signed commits must not get unsigned ones that look the same in a listing.
    """
    named = os.getenv(ENV_SIGNING_KEY_FILE, "").strip()
    if not named:
        return None
    key = Path(named).expanduser()
    if not key.is_file() or not os.access(key, os.R_OK):
        raise SigningKeyUnusable(
            f"{ENV_SIGNING_KEY_FILE} names {key}, which is not a readable file. Commits are signed with that "
            "key, so nothing is committed until it is there — or the variable is unset."
        )
    return key


def recording_identity() -> str:
    """Who the server records as having made a judgement it stores: the configured identity."""
    return load_service_git_identity().attribution
