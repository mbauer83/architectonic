"""Composing the access runtime a backend starts with, from the settings document.

Apart from the entry point so that file stays about the process: this is the one decision "does this
backend serve accounts, and may it", made before anything is indexed.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from src.application.access.acting import serve_accounts_only
from src.application.group_registry import group_registry_path, load_group_registry
from src.config.auth_settings import AuthSettingsInvalid, auth_settings
from src.config.secret_files import SecretFileUnreadable
from src.infrastructure.backend.server_roots import served_engagement_name
from src.infrastructure.identity.deployment import open_access
from src.infrastructure.identity.runtime import AccessRuntime, AccessUnavailable

logger = logging.getLogger(__name__)


def _declared_spaces_of(engagement_root: Path) -> Callable[[], frozenset[str]]:
    """Reads the engagement's declared spaces, again only when its group registry file has changed: the
    answer is asked for with every request's scope mask, and the file changes a few times a year."""
    groups_file = group_registry_path(engagement_root)
    read: tuple[tuple[int, int] | None, frozenset[str]] = (None, frozenset())

    def declared() -> frozenset[str]:
        nonlocal read
        try:
            stat = groups_file.stat()
            stamp: tuple[int, int] | None = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if stamp != read[0] or stamp is None:
            read = (stamp, frozenset(space.slug for space in load_group_registry(engagement_root).spaces))
        return read[1]

    return declared


def open_configured_access(refuse: Callable[[str], NoReturn], engagement_root: Path) -> AccessRuntime:
    """The access runtime the settings ask for. A backend that must not serve accounts as configured is
    refused through `refuse`, with what to do about it.

    Where accounts are served, the process from here on acts as nobody unless a principal is bound.
    """
    engagement = served_engagement_name(engagement_root, start=Path.cwd())
    try:
        access = open_access(
            auth_settings(), workspace=Path.cwd(), engagement=engagement,
            spaces=_declared_spaces_of(engagement_root),
        )
    except (AccessUnavailable, AuthSettingsInvalid, SecretFileUnreadable) as exc:
        refuse(str(exc))
    if access.identity is not None:
        serve_accounts_only()
        logger.info(
            "Serving accounts (auth.mode: required) over %s at %s",
            access.settings.transport, access.settings.public_origin,
        )
    return access
