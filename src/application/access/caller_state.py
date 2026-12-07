"""The identity, assignments and effective permissions a caller holds."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from src.application.access.grant_projection import grant_as_shown
from src.application.access.scope_mask import ScopeMask, cell_key
from src.application.identity.context import Identity
from src.application.identity.profile import Profile, profile_of
from src.application.identity.roles import grants_held_by
from src.application.identity.system_administrators import is_system_administrator
from src.domain.identity.principal import Principal, SessionCredential, TokenCredential


def _credential(principal: Principal) -> str:
    match principal.credential:
        case SessionCredential():
            return "session"
        case TokenCredential():
            return "token"
        case _:
            return "implicit"


def _profile(
    profile: Profile | None, *, provider_issuer: str | None, provider_label: str | None,
) -> dict[str, Any] | None:
    if profile is None:
        return None
    return {
        "email": profile.email, "origin": "local" if profile.provider is None else "provider",
        "provider": profile.provider,
        "provider_label": provider_label if profile.provider == provider_issuer else None,
        "expires_at": profile.expires_at,
        "groups": [
            {"id": group.id, "name": group.name, "source": group.source, "expires_at": group.expires_at}
            for group in profile.groups
        ],
    }


def _principal_and_grants(
    identity: Identity | None, principal: Principal, *, now: int,
    provider_issuer: str | None, provider_label: str | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if identity is None:
        return {
            "id": principal.id, "login": None, "display_name": None, "system_administrator": True,
            "credential": "implicit", "password_change_required": False, "profile": None,
        }, None
    with identity.store.reading() as view:
        account = view.account(principal.id)
        administers = is_system_administrator(view, principal.id, now)
        profile = profile_of(view, principal.id, now)
        held = grants_held_by(view, principal.id, now)
    return {
        "profile": _profile(profile, provider_issuer=provider_issuer, provider_label=provider_label),
        "id": principal.id,
        "login": account.login if account else None,
        "display_name": account.display_name if account else None,
        "system_administrator": administers,
        "credential": _credential(principal),
        "password_change_required": (
            isinstance(principal.credential, SessionCredential) and principal.credential.password_change_due
        ),
    }, {
        "direct": [grant_as_shown(grant) for grant in held.direct],
        "through_groups": [grant_as_shown(grant) for grant in held.through_groups],
    }


def _mask(mask: ScopeMask) -> dict[str, Any]:
    return {
        "version": mask.key.version,
        "cells": [
            {
                "repository": cell.repository, "space": cell.space, "kind": cell.kind, "type": cell.artifact_type,
                "read": cell in mask.readable, "write": cell in mask.writable,
            }
            for cell in sorted(mask.readable | mask.writable, key=cell_key)
        ],
    }


def read_caller_access(
    principal: Principal | None, *, identity: Identity | None, mask_of: Callable[[Principal], ScopeMask],
    engagement: str | None, readable_engagements: list[str], now: int,
    provider_issuer: str | None = None, provider_label: str | None = None,
) -> dict[str, Any]:
    """Project the caller's own account, role assignments and permission mask for this address."""
    if principal is None:
        return {
            "authenticated": False, "principal": None, "mask": None,
            "engagements": [], "grants": None, "engagement": None,
        }
    account, grants = _principal_and_grants(
        identity, principal, now=now, provider_issuer=provider_issuer, provider_label=provider_label,
    )
    return {
        "authenticated": True,
        "principal": account,
        "mask": _mask(mask_of(principal)),
        "engagements": readable_engagements,
        "grants": grants,
        "engagement": engagement if engagement in readable_engagements else None,
    }
