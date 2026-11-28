"""Composing the access runtime a backend starts with, from the settings document.

Apart from the entry point so that file stays about the process: this is the one decision "does this
backend serve accounts, and may it", made before anything is indexed.
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from src.application.access.acting import serve_accounts_only
from src.application.access.reader_visibility import SpaceContent
from src.application.group_registry import group_registry_path, load_group_registry
from src.config.auth_settings import AuthSettingsInvalid, auth_settings
from src.config.secret_files import SecretFileUnreadable
from src.domain.identity.principal import Principal
from src.infrastructure.backend.server_roots import served_engagement_name
from src.infrastructure.identity.deployment import open_access
from src.infrastructure.identity.runtime import AccessRuntime, AccessUnavailable
from src.infrastructure.rest.routers import _served

logger = logging.getLogger(__name__)


def access_at(base: AccessRuntime) -> AccessRuntime:
    """`base` for the engagement the current unit of work addressed. Work that addressed none — every
    request of a backend serving one engagement at its plain addresses — is decided by `base` as it is."""
    name = _served.bound_name()
    served = _served.find(name) if name is not None else None
    if name is None or served is None:
        return base
    return base.at(name, _space_content_of(served.root))


def readable_engagements(access: AccessRuntime, principal: Principal) -> list[str]:
    """The served engagements `principal` reads something of, in the order they are served."""
    return [
        served.name for served in _served.served()
        if access.at(served.name, _space_content_of(served.root)).reads_something_here(principal)
    ]


@functools.cache
def _space_content_of(engagement_root: Path) -> Callable[[], SpaceContent]:
    """Reads which groups each space of the engagement holds, again only when its group registry file has
    changed: the answer is asked for with every request's scope mask, and the file changes rarely.

    The one place this process learns where spaces are kept."""
    groups_file = group_registry_path(engagement_root)
    read: tuple[tuple[int, int] | None, SpaceContent] = (None, {})

    def content() -> SpaceContent:
        nonlocal read
        try:
            stat = groups_file.stat()
            stamp: tuple[int, int] | None = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if stamp != read[0] or stamp is None:
            read = (stamp, load_group_registry(engagement_root).space_content())
        return read[1]

    return content


def open_configured_access(refuse: Callable[[str], NoReturn], engagement_root: Path) -> AccessRuntime:
    """The access runtime the settings ask for. A backend that must not serve accounts as configured is
    refused through `refuse`, with what to do about it.

    Where accounts are served, the process from here on acts as nobody unless a principal is bound.
    """
    engagement = served_engagement_name(engagement_root, start=Path.cwd())
    try:
        access = open_access(
            auth_settings(), workspace=Path.cwd(), engagement=engagement,
            spaces=_space_content_of(engagement_root),
            served=lambda: [(served.name, _space_content_of(served.root)) for served in _served.served()],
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
