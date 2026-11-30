"""Whether a caller administers a place, asked the way every operation is decided."""

from __future__ import annotations

from typing import Any

from src.application.access.authorization import Permitted
from src.application.identity.groups import Administers
from src.application.identity.ports import IdentityView
from src.application.identity.system_administrators import system_administrators
from src.application.operations import CATALOG
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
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


#: Whoever may give the place's roles administers it.
_GIVES_ROLES = "access_assign_engagement_role"


def administrators_of(access: AccessRuntime, place: GrantScope) -> list[dict[str, Any]]:
    """The usable accounts that administer `place` — give its roles — with whether each is a system
    administrator, by login."""
    now = epoch_seconds()
    with access.accounts.store.reading() as view:
        owners = system_administrators(view, now)
        return [
            {"id": account.id, "login": account.login, "display_name": account.display_name,
             "system_administrator": account.id in owners}
            for account in view.accounts()
            if account.login is not None and account.usable_at(now)
            and administers(access, Principal(account.id, SessionCredential("")), _GIVES_ROLES)(view, place)
        ]
