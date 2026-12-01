"""How far the assurance store is read over plain HTTP, read and stated by a system administrator (7.3).

Where accounts are served over plain HTTP the store serves up to TLP:GREEN unless a system administrator
states another level here; the statement is kept with who made it and when. Null goes back to TLP:GREEN.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from src.application.identity.assurance_transport import state_transport_cap, transport_cap
from src.application.identity.context import IdentityRefused
from src.domain.clock import epoch_seconds
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import AssuranceTransportResponse
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY, error_response

router = APIRouter(tags=[TAG_ACCESS_POLICY])

_ADDRESS = "/admin/api/access/assurance-transport"


class AssuranceTransportChange(Stated):
    #: The most sensitive level the store serves over plain HTTP, one of TLP:WHITE, TLP:GREEN, TLP:AMBER and
    #: TLP:RED; null: the default, TLP:GREEN.
    level: str | None = Field(strict=True)


def _read(access: AccessRuntime) -> dict[str, Any]:
    with access.accounts.store.reading() as view:
        cap = transport_cap(view)
    return {
        "applies": access.serves_accounts_over_http, "level": cap.level, "default": cap.default,
        "changed_at": cap.stated.changed_at if cap.stated is not None else None,
        "changed_by": cap.stated.changed_by if cap.stated is not None else None,
    }


@router.get(_ADDRESS, response_model=AssuranceTransportResponse,
            summary="How far the assurance store is read over plain HTTP")
def read_assurance_transport(request: Request, access: AccessRuntime = Depends(access_dependency)) -> dict[str, Any]:
    """The most sensitive level the assurance store serves where accounts are served over plain HTTP, the
    default it replaces, whether it applies to this deployment, and who stated it where it is not the
    default."""
    account_caller(request, access)
    return _read(access)


@router.put(_ADDRESS, response_model=AssuranceTransportResponse,
            summary="State how far the assurance store is read over plain HTTP",
            responses={422: error_response("The level is not one of the TLP order's")})
def replace_assurance_transport(
    body: AssuranceTransportChange, request: Request, access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """State the most sensitive level served over plain HTTP; null goes back to TLP:GREEN. It holds from the
    next request. Each reader is still held to their clearance and the deployment's `max_classification`."""
    caller = account_caller(request, access)
    try:
        state_transport_cap(access.accounts, body.level, by=caller.id, now=epoch_seconds())
    except IdentityRefused as refused:
        raise identity_refusal(refused) from refused
    return _read(access)
