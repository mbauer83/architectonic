"""A role assignment as every answer of the access area shows it (`contracts.access.GrantResponse`)."""

from __future__ import annotations

from typing import Any

from src.application.access.grants import Grant


def grant_as_shown(grant: Grant) -> dict[str, Any]:
    return {
        "subject_kind": grant.subject_kind, "subject_id": grant.subject_id, "role": grant.role,
        "engagement": grant.scope.engagement, "space": grant.scope.space, "expires_at": grant.expires_at,
    }
