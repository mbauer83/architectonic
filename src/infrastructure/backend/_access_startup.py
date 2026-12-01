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
from src.config.auth_settings import AuthSettingsInvalid, auth_settings
from src.config.limits_settings import LimitsSettingsInvalid, limits_settings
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
    return base.at(name, None)


def readable_engagements(access: AccessRuntime, principal: Principal) -> list[str]:
    """The served engagements `principal` reads something of, in the order they are served."""
    return [
        served.name for served in _served.served()
        if access.at(served.name, None).reads_something_here(principal)
    ]


def present_entity_types(engagement: str | None) -> frozenset[str]:
    """The entity types present in the engagement's repository and the baseline it is read over: what the
    scope mask's type axis is drawn over. None found where the engagement is not served."""
    served = _served.find(engagement) if engagement is not None else None
    if served is None:
        return frozenset()
    return frozenset(record.artifact_type for record in served.repo.list_entities())


def open_configured_access(refuse: Callable[[str], NoReturn], engagement_root: Path) -> AccessRuntime:
    """The access runtime the settings ask for. A backend that must not serve accounts as configured is
    refused through `refuse`, with what to do about it.

    Where accounts are served, the process from here on acts as nobody unless a principal is bound.
    """
    engagement = served_engagement_name(engagement_root, start=Path.cwd())
    try:
        access = open_access(
            auth_settings(), workspace=Path.cwd(), engagement=engagement,
            served=lambda: [(served.name, None) for served in _served.served()],
            entity_types=present_entity_types,
        )
        if access.identity is not None:
            # Read here only to refuse a section that cannot be acted on before anything is served.
            limits_settings()
    except (AccessUnavailable, AuthSettingsInvalid, LimitsSettingsInvalid, SecretFileUnreadable) as exc:
        refuse(str(exc))
    if access.identity is not None:
        serve_accounts_only()
        logger.info(
            "Serving accounts (auth.mode: required) over %s at %s",
            access.settings.transport, access.settings.public_origin,
        )
    return access
