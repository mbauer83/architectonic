"""The assurance reach of a principal on a running backend: the one place it is composed (7.1, 7.3, 7.5).

The lowest of the deployment's `max_classification`, the principal's clearance and, where accounts are
served over plain HTTP, the transport's cap — TLP:GREEN unless a system administrator stated another
level — together with the engagements whose items the principal reads (`access.clearance`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from src.application.access.authorization import Authorizer, PrincipalDirectory
from src.application.access.clearance import (
    HTTP_DEFAULT_CAP,
    AssuranceReach,
    EngagementReach,
    clearance_of,
    reach,
)
from src.application.identity.assurance_transport import http_cap
from src.application.identity.context import Identity
from src.domain.identity.principal import ImplicitCredential, Principal


class AccessRuntime(PrincipalDirectory, Protocol):
    """What the reach is composed from: the backend's access runtime, for the engagement a request addressed."""

    @property
    def engagement(self) -> str | None: ...
    @property
    def authorizer(self) -> Authorizer: ...
    @property
    def identity(self) -> Identity | None: ...
    @property
    def serves_accounts_over_http(self) -> bool: ...
    def everywhere(self) -> Sequence[AccessRuntime]: ...
    def reads_something_here(self, principal: Principal) -> bool: ...


def assurance_reach_of(access: AccessRuntime, principal: Principal) -> AssuranceReach:
    """How far into the assurance store `principal` reads and writes through `access`."""
    from src.config.storage_settings import storage_assurance_max_classification  # noqa: PLC0415

    cleared = clearance_of(principal, directory=access, authorizer=access.authorizer, engagement=access.engagement)
    return reach(
        deployment_ceiling=storage_assurance_max_classification(), clearance=cleared,
        transport_cap=transport_cap(access), engagements=engagement_reach_of(access, principal),
    )


def transport_cap(access: AccessRuntime) -> str | None:
    """What plain HTTP lets the store serve to accounts; None where nothing about the transport caps it."""
    if not access.serves_accounts_over_http:
        return None
    if access.identity is None:
        return HTTP_DEFAULT_CAP
    with access.identity.store.reading() as view:
        return http_cap(view)


def engagement_reach_of(access: AccessRuntime, principal: Principal) -> EngagementReach:
    """The engagements whose assurance items `principal` reads: those served that it reads something of, as
    the engagement switcher lists them. The local user and the server's own work read every item."""
    if access.identity is None or isinstance(principal.credential, ImplicitCredential):
        return EngagementReach.unrestricted(access.engagement)
    everywhere = access.everywhere()
    return EngagementReach(
        access.engagement,
        frozenset(str(here.engagement) for here in everywhere if here.reads_something_here(principal)),
        tuple(str(here.engagement) for here in everywhere),
    )
