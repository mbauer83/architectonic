"""Where a review of the enterprise repository is decided: the deployment that holds authority over it.

That is the deployment serving in admin mode with the enterprise repository mounted. Anywhere else there is
nothing to review against and no credential to merge with, and the review operations say so.
"""

from __future__ import annotations

from pathlib import Path


class NoEnterpriseAuthority(RuntimeError):
    """This deployment does not hold authority over the enterprise repository."""


def reviewed_repository() -> Path:
    """The enterprise checkout reviews are read and decided in, or `NoEnterpriseAuthority`."""
    from src.infrastructure.rest.routers import state  # noqa: PLC0415 — the process's served deployment

    root = state.maybe_enterprise_root()
    if not state.is_admin_mode() or root is None:
        raise NoEnterpriseAuthority(
            "This deployment holds no authority over the enterprise repository, so it reviews nothing. Proposed "
            "changes are reviewed on the deployment that serves the enterprise repository in admin mode."
        )
    return root
