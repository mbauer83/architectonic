"""Giving the assurance items no engagement was recorded for to one engagement — a system administrator's
act (7.5), refused to everyone else by a shipped policy as unlocking the store is."""

from __future__ import annotations

from fastapi import APIRouter

from src.application.assurance.engagement_assignment import (
    Assigned,
    AssignmentLocked,
    AssignmentPlan,
    NotServed,
    SecurityRecords,
    apply_assignment,
    plan_assignment,
    planned,
)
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
    #: Answer what would be given, writing nothing. As on every write, leaving it out does not commit.
    dry_run: bool = True


class EngagementAssignmentResponse(Closed):
    """What the assignment did, within the caller's own view of the store."""

    engagement: str
    #: Analyses and nodes with no engagement, within the caller's view, given `engagement`.
    assigned: int
    #: Edges with no engagement whose two ends are both of `engagement` and within view, given it too.
    edges_assigned: int
    #: Groups that file analyses and record no engagement, given `engagement`. A group carries no level, so
    #: every such group is within view.
    groups_assigned: int
    #: Security-signal snapshots with no engagement, within view, given `engagement`; their components and
    #: findings are read with it.
    snapshots_assigned: int
    #: VEX assessment revisions with no engagement, within view, given `engagement`.
    assessments_assigned: int
    #: Records with no engagement above what the caller may read: left as they are, not named.
    outside_view: int
    #: Whether this was a dry run, which counts what would be given and writes nothing.
    dry_run: bool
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
    """The analyses, nodes, security-signal snapshots and VEX assessments that record no engagement and that the
    caller may read — at their level, under the caller's own clearance and the transport's cap — are given
    `engagement`, which must be one this server serves, and so are the edges with none between two of its items
    within view, and the groups with none that file analyses. A snapshot's components and findings are read with
    its engagement. A record that records an engagement keeps it; one above the caller's view is left unassigned
    and counted, not named. With `dry_run`, the default, the answer counts what would be given and nothing is
    written. For a system administrator only.
    Until this is done on a server serving several engagements, such records are read only by a principal who
    reads every engagement served."""
    ctx = get_assurance_context()
    store, policy = ctx.store, exposure_policy_of(ctx)
    served = [engagement.name for engagement in _served.served()]
    security = (
        SecurityRecords(ctx.snapshot_store, ctx.vex_store)
        if ctx.snapshot_store is not None and ctx.vex_store is not None else None
    )

    def assigned() -> Assigned | AssignmentLocked | NotServed:
        plan = plan_assignment(store, body.engagement, served=served, admits=policy.admits, security=security)
        if not isinstance(plan, AssignmentPlan):
            return plan
        return planned(plan) if body.dry_run else apply_assignment(store, plan)

    answer = run_write(assigned)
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
        "groups_assigned": answer.groups_assigned,
        "snapshots_assigned": answer.snapshots_assigned, "assessments_assigned": answer.assessments_assigned,
        "outside_view": answer.outside_view, "dry_run": body.dry_run, "message": _said(answer, dry_run=body.dry_run),
    }


def _said(answer: Assigned, *, dry_run: bool) -> str:
    """What happened, or would: said plainly where nothing was within view."""
    verb = "would be" if dry_run else "were"
    beyond = (
        f" {answer.outside_view} unassigned record(s) are above what you may read and {verb} left as they are."
        if answer.outside_view else ""
    )
    security = answer.snapshots_assigned + answer.assessments_assigned
    if answer.assigned + answer.edges_assigned + answer.groups_assigned + security == 0:
        nothing = "would be" if dry_run else "was"
        return f"No unassigned record is within your view, so nothing {nothing} given to {answer.engagement}.{beyond}"
    groups = f", {answer.groups_assigned} group(s)" if answer.groups_assigned else ""
    records = (
        f", {answer.snapshots_assigned} security snapshot(s), {answer.assessments_assigned} VEX assessment(s)"
        if security else ""
    )
    return (
        f"{answer.assigned} item(s){groups}{records} and {answer.edges_assigned} edge(s) {verb} given to"
        f" {answer.engagement}.{beyond}"
    )
