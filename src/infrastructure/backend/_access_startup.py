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
from src.config.secret_files import SecretFileUnreadable
from src.infrastructure.backend.server_roots import served_engagement_name
from src.infrastructure.identity.deployment import open_access
from src.infrastructure.identity.runtime import AccessRuntime, AccessUnavailable

logger = logging.getLogger(__name__)


def open_configured_access(refuse: Callable[[str], NoReturn], engagement_root: Path) -> AccessRuntime:
    """The access runtime the settings ask for. A backend that must not serve accounts as configured is
    refused through `refuse`, with what to do about it.

    Where accounts are served, the process from here on acts as nobody unless a principal is bound.
    """
    engagement = served_engagement_name(engagement_root, start=Path.cwd())
    try:
        access = open_access(auth_settings(), workspace=Path.cwd(), engagement=engagement)
    except (AccessUnavailable, AuthSettingsInvalid, SecretFileUnreadable) as exc:
        refuse(str(exc))
    if access.identity is not None:
        serve_accounts_only()
        logger.info(
            "Serving accounts (auth.mode: required) over %s at %s",
            access.settings.transport, access.settings.public_origin,
        )
    return access
