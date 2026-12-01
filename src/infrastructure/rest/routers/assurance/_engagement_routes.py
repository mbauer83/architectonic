"""Giving the assurance items no engagement was recorded for to one engagement — a system administrator's
act (7.5), refused to everyone else by a shipped policy as unlocking the store is."""

from __future__ import annotations

from fastapi import APIRouter

from src.application.assurance.engagement_assignment import Assigned, AssignmentLocked, assign_unassigned
from src.application.assurance.exposure import exposure_policy_of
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
    """What the assignment did, within the caller's own view of the store."""

    engagement: str
    #: Analyses and nodes with no engagement, within the caller's view, given `engagement`.
    assigned: int
    #: Edges with no engagement whose two ends are both of `engagement` and within view, given it too.
    edges_assigned: int
    #: Analyses and nodes with no engagement above what the caller may read: left as they are, not named.
    outside_view: int
    #: What happened, in a sentence: said plainly where nothing was within view.
    message: str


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
    """The analyses and nodes that record no engagement and that the caller may read — at their level, under
    the caller's own clearance and the transport's cap — are given `engagement`, which must be one this server
    serves, and so are the edges with none between two of its items within view. An item that records an
    engagement keeps it; one above the caller's view is left unassigned and counted, not named. For a system
    administrator only. Until this is done on a server serving several engagements, such items are read only
    by a principal who reads every engagement served."""
    ctx = get_assurance_context()
    store, policy = ctx.store, exposure_policy_of(ctx)
    served = [engagement.name for engagement in _served.served()]
    answer = run_write(lambda: assign_unassigned(store, body.engagement, served=served, admits=policy.admits))
    if isinstance(answer, AssignmentLocked):
        raise store_locked()
    if not isinstance(answer, Assigned):
        message = f"{body.engagement!r} is not an engagement this server serves."
        raise ApiError(
            422, "validation_error", message,
            ValidationErrorDetails(field_errors=[FieldError(field="engagement", message=message)]),
        )
    return {
        "engagement": answer.engagement, "assigned": answer.assigned, "edges_assigned": answer.edges_assigned,
        "outside_view": answer.outside_view, "message": _said(answer),
    }


def _said(answer: Assigned) -> str:
    beyond = (
        f" {answer.outside_view} unassigned item(s) are above what you may read and were left as they are."
        if answer.outside_view else ""
    )
    if answer.assigned == 0 and answer.edges_assigned == 0:
        return f"No unassigned item is within your view, so nothing was given to {answer.engagement}.{beyond}"
    return (
        f"{answer.assigned} item(s) and {answer.edges_assigned} edge(s) were given to {answer.engagement}.{beyond}"
    )
