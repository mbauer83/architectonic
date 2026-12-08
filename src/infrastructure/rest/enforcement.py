"""The enforcement dependency every REST operation runs behind.

Installed once, on the application, so it is in front of every route there is and of every route added
later: an operation cannot be served without it. It finds the operation the request addresses in the route
policy, and asks the access runtime whether the request's principal may perform it. A refusal is the typed
403 every other refused request gets, carrying the reason a client branches on.

An operation the route policy declares `public` is answered for a request without a principal; with one,
it is decided like any other.
"""

from __future__ import annotations

from fastapi import Request

from src.application.access.authorization import Denied
from src.application.identity.leaked_tokens import CREDENTIAL_IN_CONTENT, REFUSAL, carries_a_token
from src.domain.operation_resource import ResourceReference
from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails
from src.infrastructure.rest.dependencies import access_dependency, keep_decision_entry, principal_of
from src.infrastructure.rest.route_policy import BY_KEY


def enforce_operation(request: Request) -> None:
    """Refuse the request unless its principal may perform the operation it addresses."""
    route = request.scope.get("route")
    row = BY_KEY.get((request.method, getattr(route, "path", "")))
    if row is None:
        # Not an operation of the manifest: the health check, a documentation page. Registration already
        # refuses an API route without a row, so nothing that reads or writes content passes here.
        return
    principal = principal_of(request)
    if principal is None:
        if row.gate == "public":
            return
        raise ApiError(401, "unauthenticated", "Log in to use this deployment.")
    operation = row.operation

    def resource() -> ResourceReference:
        return operation.resolve({**request.query_params, **request.path_params})

    decided = access_dependency(request).decided(principal, operation, resource)
    keep_decision_entry(request, decided.entry_id)
    decision = decided.decision
    if isinstance(decision, Denied):
        raise ApiError(403, "forbidden", decision.message, DenialDetails(reason_code=decision.reason))


async def refuse_a_token_in_content(request: Request) -> None:
    """Refuse a write to a repository or to the assurance store whose body carries a personal access token.

    The body is read here and kept by the request, so the handler reads the same bytes.
    """
    row = BY_KEY.get((request.method, getattr(request.scope.get("route"), "path", "")))
    if row is None or row.mutation_domain not in ("repository", "assurance"):
        return
    if carries_a_token(await request.body()):
        raise ApiError(422, CREDENTIAL_IN_CONTENT, REFUSAL)
