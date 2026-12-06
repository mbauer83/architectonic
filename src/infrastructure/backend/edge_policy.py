"""The layers every request passes before the application sees it, installed in their one order.

Starlette runs the middleware added last first, so the order here is outermost last:

0. `LimitsBeforeSignIn` counts what is asked by nobody, inside authentication, which observes who asks
   and from where.
1. `Authentication` resolves who the request acts as, or refuses it — for the REST API, the documentation
   pages and the MCP mounts alike, and before any layer that could answer (a conditional read included).
2. `HostGuard` refuses a request addressed to a name this backend does not serve, before any other
   layer — the MCP mounts and the GUI's files included (DNS rebinding).
3. `SecurityHeaders` is outside even that, so every response carries the content policy, the guard's
   refusal too, and where accounts are served over HTTPS, `Strict-Transport-Security`.
"""

from __future__ import annotations

from fastapi import FastAPI

from src.infrastructure.backend.authentication import Authentication, is_public_operation
from src.infrastructure.backend.engagement_address import EngagementAddress
from src.infrastructure.backend.host_guard import HostGuard
from src.infrastructure.backend.limits_before_sign_in import LimitsBeforeSignIn
from src.infrastructure.backend.security_headers import SecurityHeaders
from src.infrastructure.identity.runtime import AccessRuntime


def install_edge_policy(app: FastAPI, *, documentation_pages: frozenset[str], access: AccessRuntime) -> None:
    """Install authentication, the host guard and the security headers as the application's outermost layers.

    Call it after every other middleware, so nothing ends up outside them.
    """
    app.add_middleware(LimitsBeforeSignIn)
    app.add_middleware(Authentication, access=access, is_public=is_public_operation)
    # Outside authentication: what needs a principal is decided on the address without its engagement.
    app.add_middleware(EngagementAddress)
    app.add_middleware(HostGuard)
    # HSTS where the deployment declares it is reached over HTTPS; the browser ignores it over plain HTTP.
    over_https = access.settings.required and access.settings.transport == "https"
    app.add_middleware(SecurityHeaders, is_documentation=documentation_pages.__contains__, over_https=over_https)
