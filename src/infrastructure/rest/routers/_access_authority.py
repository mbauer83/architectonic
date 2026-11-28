"""Whether a caller administers a place, asked the way every operation is decided."""

from __future__ import annotations

from src.application.access.authorization import Permitted
from src.application.identity.groups import Administers
from src.application.identity.ports import IdentityView
from src.application.operations import CATALOG
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal
from src.domain.operation_resource import Deployment, RepositoryResource, ResourceReference
from src.infrastructure.identity.runtime import AccessRuntime


def administers(access: AccessRuntime, principal: Principal, operation_id: str) -> Administers:
    """Whether the caller administers a scope, by the same decision every operation gets. A scope of
    another engagement than the one this address serves cannot be judged here, so only the deployment's
    administration covers it."""
    operation = CATALOG.by_id[operation_id]

    def of(view: IdentityView, scope: GrantScope) -> bool:
        place: ResourceReference
        if scope.engagement is None or scope.engagement != access.engagement:
            place = Deployment()
        else:
            place = RepositoryResource("engagement", space_id=scope.space)
        return isinstance(access.would_permit_in(view, principal, operation, lambda: place), Permitted)

    return of
