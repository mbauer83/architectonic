"""The one refusal of a repository that cannot be served as it stands.

Every check made of a repository before it is served raises this, with what to fix. Start-up stops the
backend on it; attaching an engagement while the backend runs refuses that engagement and serves on.
"""

from __future__ import annotations


class RepositoryNotServable(RuntimeError):
    """The repository is not served; the message says why and what to fix."""
