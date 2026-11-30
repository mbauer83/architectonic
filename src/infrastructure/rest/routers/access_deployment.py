"""How the deployment is configured to be reached, read back by a system administrator."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access_reads import DeploymentAccessResponse
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_POLICY

router = APIRouter(tags=[TAG_ACCESS_POLICY])


@router.get("/admin/api/access/deployment", response_model=DeploymentAccessResponse,
            summary="How this deployment is configured to be reached")
def read_deployment_access(request: Request, access: AccessRuntime = Depends(access_dependency)) -> dict[str, Any]:
    """What the settings state about reaching this deployment: its transport and address, the networks it
    accepts, how long a session lasts, who logs in with a password, whether it sends e-mail, and the
    identity provider. One answer for the page that today has to be told these by whoever wrote the
    settings. It is what the process started with; nothing here changes it, and no secret is in it."""
    account_caller(request, access)
    settings, provider = access.settings, access.sso
    return {
        "mode": settings.mode, "transport": settings.transport, "public_origin": settings.public_origin,
        "client_networks": list(settings.client_networks), "trusted_proxies": list(settings.trusted_proxies),
        "client_address_header": settings.client_address_header,
        "session_idle_seconds": settings.session_idle_seconds,
        "session_absolute_seconds": settings.session_absolute_seconds,
        "login_failure_limit": settings.login_failure_limit, "login_lock_seconds": settings.login_lock_seconds,
        "token_default_days": settings.token_default_days, "token_max_days": settings.token_max_days,
        "password_login": settings.password_login,
        "initial_password_allowed": settings.initial_password_allowed,
        "mail_configured": access.mailer.sends,
        "mcp_oauth": access.oauth is not None,
        "sso": {
            "issuer": provider.issuer, "label": provider.label, "leeway_seconds": settings.oidc_leeway_seconds,
        } if provider is not None else None,
    }
