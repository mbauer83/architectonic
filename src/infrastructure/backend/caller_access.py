"""Supply the addressed engagement and access runtime to the caller's access read."""

from __future__ import annotations

from typing import Any

from src.application.access.caller_state import read_caller_access
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import Principal
from src.infrastructure.backend._access_startup import readable_engagements
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.routers import _served


def caller_access(access: AccessRuntime, principal: Principal | None) -> dict[str, Any]:
    served = _served.current()
    return read_caller_access(
        principal, identity=access.identity, mask_of=access.mask_of,
        engagement=served.name if served is not None else None,
        readable_engagements=readable_engagements(access, principal) if principal is not None else [],
        now=epoch_seconds(),
        provider_issuer=access.sso.issuer if access.sso is not None else None,
        provider_label=access.sso.label if access.sso is not None else None,
    )
