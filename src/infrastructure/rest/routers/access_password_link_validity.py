"""How long a link that sets a password stays usable, read and stated by a system administrator on the
deployment's e-mail page. A value outside its range is refused with the range named; null goes back to
the deployment's setting."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from src.application.identity.context import IdentityRefused
from src.application.identity.link_validity import LinkValidity, link_validity, state_link_validity
from src.domain.clock import epoch_seconds
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import PasswordLinkValidityResponse
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY, error_response

router = APIRouter(tags=[TAG_ACCESS_POLICY])

_ADDRESS = "/admin/api/access/password-link-validity"


class PasswordLinkValidityChange(Stated):
    #: How long a reset link stays usable, in minutes; null: the setting `auth.reset_minutes` holds.
    reset_minutes: int | None = Field(strict=True)
    #: How long an invitation link stays usable, in hours; null: the setting `auth.invite_hours` holds.
    invitation_hours: int | None = Field(strict=True)


def _shown(validity: LinkValidity) -> dict[str, Any]:
    held_to, stated = validity.held_to, validity.stated
    return {
        "unit": held_to.unit, "value": validity.value, "setting": validity.setting,
        "minimum": held_to.minimum, "maximum": held_to.maximum,
        "changed_at": stated.changed_at if stated is not None else None,
        "changed_by": stated.changed_by if stated is not None else None,
    }


def _read(access: AccessRuntime) -> dict[str, Any]:
    identity = access.accounts
    with identity.store.reading() as view:
        return {
            "reset": _shown(link_validity(view, identity.periods, "reset")),
            "invitation": _shown(link_validity(view, identity.periods, "invite")),
        }


@router.get(_ADDRESS, response_model=PasswordLinkValidityResponse,
            summary="How long the links that set a password stay usable")
def read_password_link_validity(
    request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """The validity in force of a reset link and of an invitation link, the deployment's setting for
    each, the range each is held to, and who stated the value in force where it is not the setting."""
    account_caller(request, access)
    return _read(access)


@router.put(_ADDRESS, response_model=PasswordLinkValidityResponse,
            summary="State how long the links that set a password stay usable",
            responses={422: error_response("A value is outside its range; the refusal names the range")})
def replace_password_link_validity(
    body: PasswordLinkValidityChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """State both validities; null goes back to the setting. A link issued before keeps its end. A value
    outside its range — a reset link from 5 minutes to 12 hours, an invitation from 1 hour to 7 days —
    is refused on its field with the range named, and neither is changed."""
    caller = account_caller(request, access)
    try:
        state_link_validity(
            access.accounts, {"reset": body.reset_minutes, "invite": body.invitation_hours},
            by=caller.id, now=epoch_seconds(),
        )
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _read(access)
