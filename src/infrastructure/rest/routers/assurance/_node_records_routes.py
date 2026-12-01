"""The whole records of several assurance nodes, read by id in one request.

A listing row names a node; the record describes it — its attributes, its text, when it was made. The
node list answers rows, so a reader that needs what a row leaves out for many nodes at once (the GRC
wizard reads each risk's treatment and each obligation's citation from its attributes) names them
here rather than reading one node per request.

Exposure-filtered like the direct read (`/api/assurance/nodes/{node_id}`), through the one policy of the
request: an id absent, above the reader's ceiling or of an engagement the reader does not read is listed
in ``not_found``, all indistinguishable, and a locked store is 423.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from src.application.assurance.exposure import exposure_policy_of
from src.application.assurance.node_listing import RECORDS_PER_READ, visible_records
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.rest.contracts.assurance_nodes import AssuranceNodeRecordsResponse
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_NODES
from src.infrastructure.rest.routers.assurance._http import locked_response as _locked_response
from src.infrastructure.rest.routers.assurance._http import ok as _ok

node_records_router = APIRouter(tags=[TAG_ASSURANCE_NODES])


@node_records_router.get("/api/assurance/node-records", response_model=AssuranceNodeRecordsResponse)
def read_assurance_node_records(
    node_id: Annotated[list[str], Query(
        description=f"A node to read whole; repeat for each, at most {RECORDS_PER_READ}.",
    )],
) -> JSONResponse:
    """The whole records of the nodes named, in the order named; ``not_found`` lists the rest."""
    named = list(dict.fromkeys(node_id))
    if len(named) > RECORDS_PER_READ:
        raise ApiError(
            422, "validation_error", f"at most {RECORDS_PER_READ} node ids per read",
            ValidationErrorDetails(field_errors=[FieldError(
                field="node_id", message=f"{len(named)} named; read them in batches of {RECORDS_PER_READ}",
            )]),
        )
    ctx = get_assurance_context()
    policy = exposure_policy_of(ctx)
    if policy.check_locked():
        raise _locked_response()
    found = visible_records(ctx.store, policy, named)
    return _ok({
        "records": found.records,
        "not_found": found.not_found,
        "visibility_limited": policy.scope().visibility_limited,
    }, AssuranceNodeRecordsResponse)
