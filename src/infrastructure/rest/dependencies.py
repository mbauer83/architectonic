"""The FastAPI dependencies that hand a request the registry and catalogs installed on its app.

Here, in the REST layer, rather than beside the installers in `app_bootstrap`: that module is what
the diagram types, the write path, the renderers and the tooling import to build a registry, and a
`Request` annotation there made every one of them import the web framework — which lives in the
`gui` dependency group and is absent from an environment that only generates types.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request

from src.domain.identity.principal import Principal
from src.domain.modules.module_registry import ModuleRegistry
from src.infrastructure.app_bootstrap import RuntimeCatalogs, module_registry_from_app, runtime_catalogs_from_app
from src.infrastructure.backend._access_startup import access_at
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.backend.edge_refusals import CLIENT_ADDRESS_KEY
from src.infrastructure.identity.runtime import AccessRuntime, single_user_access
from src.infrastructure.rest.contracts.errors import ApiError, NotConfiguredDetails

_ACCESS_STATE_KEY = "access_runtime"
#: Where a request keeps the id of the decision-log entry its enforcement made, for the handler to name.
_DECISION_ENTRY_KEY = "decision_entry_id"


def module_registry_dependency(request: Request) -> ModuleRegistry:
    """FastAPI dependency exposing the installed module registry."""
    return module_registry_from_app(request.app)


def runtime_catalogs_dependency(request: Request) -> RuntimeCatalogs:
    """FastAPI dependency exposing the installed RuntimeCatalogs."""
    return runtime_catalogs_from_app(request.app)


def install_access(app: Any, access: AccessRuntime) -> None:
    """Attach the access runtime the application was built with to its state."""
    setattr(app.state, _ACCESS_STATE_KEY, access)


def access_dependency(request: Request) -> AccessRuntime:
    """FastAPI dependency exposing the access runtime the application was built with.

    An application that was given none — a router mounted by itself — is a single-user one: it has no
    accounts, and what a single-user backend guards by other means (the local-operator gate) still holds.
    """
    access: AccessRuntime | None = getattr(request.app.state, _ACCESS_STATE_KEY, None)
    return access_at(access) if access is not None else single_user_access()


def principal_of(request: Request) -> Principal | None:
    """Who the authentication layer admitted this request as; None on a public operation reached by nobody."""
    principal: Principal | None = getattr(request.state, PRINCIPAL_KEY, None)
    return principal


def keep_decision_entry(request: Request, entry_id: str | None) -> None:
    """Keep the id of the log entry recording this request's decision, for its handler."""
    setattr(request.state, _DECISION_ENTRY_KEY, entry_id)


def decision_entry_of(request: Request) -> str | None:
    """The id of the log entry recording this request's decision; None where none was kept in full."""
    entry: str | None = getattr(request.state, _DECISION_ENTRY_KEY, None)
    return entry


def client_address_of(request: Request) -> str | None:
    """The client address the authentication layer observed for this request."""
    address: str | None = getattr(request.state, CLIENT_ADDRESS_KEY, None)
    return address


def account_caller(request: Request, access: AccessRuntime) -> Principal:
    """The account a request to an account-administration operation comes from. A backend without
    accounts has none of what those operations are about, and says so."""
    principal = principal_of(request)
    if access.identity is None or principal is None:
        raise ApiError(
            409, "not_configured", "This backend runs without accounts.",
            NotConfiguredDetails(capability="accounts", remedy="Set auth.mode: required to serve accounts."),
        )
    return principal


def caller_administers_the_deployment(request: Request) -> bool:
    """Whether the request comes from a system administrator: the single local user of a backend without
    accounts, or an account the identity store says administers the deployment."""
    access = access_dependency(request)
    principal = principal_of(request)
    if access.identity is None:
        return True
    if principal is None:
        return False
    from src.application.identity.system_administrators import is_system_administrator  # noqa: PLC0415
    from src.domain.clock import epoch_seconds  # noqa: PLC0415

    with access.identity.store.reading() as view:
        return is_system_administrator(view, principal.id, epoch_seconds())
