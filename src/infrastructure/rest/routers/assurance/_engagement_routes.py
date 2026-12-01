"""Giving the assurance items no engagement was recorded for to one engagement — a system administrator's
act (7.5), refused to everyone else by a shipped policy as unlocking the store is."""

from __future__ import annotations

from fastapi import APIRouter

from src.application.assurance.engagement_assignment import Assigned, AssignmentLocked, assign_unassigned
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.wire_shape import Closed, Stated
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_STORE, error_response
from src.infrastructure.rest.routers.assurance._http import store_locked

engagement_router = APIRouter()


class EngagementAssignmentBody(Stated):
    #: The served engagement the unassigned items are given to.
    engagement: str


class EngagementAssignmentResponse(Closed):
    """How many analyses, nodes and edges with no engagement were given `engagement`."""

    engagement: str
    assigned: int


@engagement_router.post(
    "/api/assurance/assign-engagement", tags=[TAG_ASSURANCE_STORE],
    response_model=EngagementAssignmentResponse,
    summary="Give the assurance items no engagement was recorded for to one engagement",
    responses={
        422: error_response("The engagement is not one this server serves"),
        423: error_response("The assurance store is not unlocked"),
    },
)
def assign_assurance_engagement(body: EngagementAssignmentBody) -> dict[str, object]:
    """Every analysis, node and edge that records no engagement is given `engagement`, which must be one
    this server serves; an item that records one keeps it. For a system administrator only. Until this is
    done on a server serving several engagements, such items are read only by a principal who reads every
    engagement served."""
    store = get_assurance_context().store
    served = [engagement.name for engagement in _served.served()]
    answer = run_write(lambda: assign_unassigned(store, body.engagement, served=served))
    if isinstance(answer, AssignmentLocked):
        raise store_locked()
    if not isinstance(answer, Assigned):
        message = f"{body.engagement!r} is not an engagement this server serves."
        raise ApiError(
            422, "validation_error", message,
            ValidationErrorDetails(field_errors=[FieldError(field="engagement", message=message)]),
        )
    return {"engagement": answer.engagement, "assigned": answer.assigned}
