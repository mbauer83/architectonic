"""A backend application that serves accounts, over a real identity store in a temporary directory.

The application is the product's own (`_build_app`), with the access runtime the entry point would compose
from a settings document handed in directly. The password hasher is the fixture's stand-in.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from src.application.access.activation import ActivePolicySet, PolicyActivations
from src.application.access.reader_visibility import SpaceContent
from src.application.access.scope_mask import MaskCache
from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.oauth_grants import OAuthLifetimes
from src.application.mail import Mailer, NoMailer
from src.config.auth_settings import auth_settings_from
from src.config.limits_settings import LimitsSettings
from src.domain.identity.client_networks import ClientNetworks
from src.infrastructure.access.sqlite_decision_log import SqliteDecisionLog
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.backend.authentication import REQUEST_HEADER, REQUEST_HEADER_VALUE
from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer
from src.infrastructure.identity.oauth_client_documents import ClientAdmission, ClientDocumentRefused
from src.infrastructure.identity.oidc_client import SingleSignOn
from src.infrastructure.identity.runtime import AccessRuntime, cedar_engine
from src.infrastructure.rest.rate_limits import RateLimits, install_rate_limits
from src.infrastructure.rest.request_counters import InProcessCounters
from tests.support.identity_fixtures import ENGAGEMENT, PASSWORD, identity_in
from tests.support.identity_provider import CLIENT_ID, CLIENT_SECRET, TestProvider

ORIGIN = "http://localhost:8000"
#: A client inside the ranges the network tests configure.
OFFICE_ADDRESS = "10.20.1.5"


@dataclass
class ServedAccounts:
    app: Any
    identity: Identity
    access: AccessRuntime
    origin: str

    def client(self, *, address: str = OFFICE_ADDRESS, origin: str | None = None) -> TestClient:
        """A browser at `address`. Each client has its own cookie jar."""
        return TestClient(self.app, base_url=origin or self.origin, client=(address, 50000))

    @property
    def page_headers(self) -> dict[str, str]:
        """What this deployment's own page attaches to a changing request."""
        return {REQUEST_HEADER: REQUEST_HEADER_VALUE, "Origin": self.origin}

    def log_in(self, client: TestClient, login: str, password: str = PASSWORD) -> Any:
        body = {"login": login, "password": password}
        return client.post("/api/access/session", json=body, headers=self.page_headers)


def with_the_policy_engine(
    access: AccessRuntime, *, deployment_policies: str = "", activations: PolicyActivations | None = None,
) -> AccessRuntime:
    """`access`, deciding by the shipped policies and `deployment_policies` as given — not verified, the way
    a set is in force that was activated before something under it changed. With `activations`, each
    activation is kept there, as a deployment keeps them."""
    active = ActivePolicySet(cedar_engine, policies=deployment_policies, activations=activations)
    return replace(access, authorizer=active, masks=MaskCache())


def _authorization_server(
    settings: Any, identity: Identity, client_documents: Mapping[str, bytes] | None,
) -> McpAuthorizationServer | None:
    """The MCP authorization server the settings ask for, fetching client documents from `client_documents`
    and from nowhere else."""
    if not settings.serves_mcp_oauth:
        return None

    async def fetch(url: str) -> bytes:
        if client_documents is None or url not in client_documents:
            raise ClientDocumentRefused(f"{url} is not a document this test serves")
        return client_documents[url]

    return McpAuthorizationServer(
        identity, issuer=settings.public_origin, engagement=ENGAGEMENT,
        lifetimes=OAuthLifetimes(settings.mcp_oauth_access_seconds, settings.mcp_oauth_refresh_seconds),
        fetch_document=fetch, admission=ClientAdmission.stated_by(settings),
    )


def serving_accounts(
    directory: Path, *, periods: IdentityPeriods = IdentityPeriods(), deployment_policies: str = "",
    provider: TestProvider | None = None, client_documents: Mapping[str, bytes] | None = None,
    spaces: Callable[[], SpaceContent] | None = None, mailer: Mailer | None = None,
    activations: PolicyActivations | None = None, entity_types: Callable[[str | None], Iterable[str]] | None = None,
    served: Callable[[], Sequence[tuple[str, Callable[[], SpaceContent] | None]]] | None = None,
    **auth: object,
) -> ServedAccounts:
    """An application under `auth.mode: required`, with `auth` overriding the section's other values.

    With `provider`, the deployment offers single sign-on through it, registered as a confidential client."""
    stated = {"mode": "required", "transport": "http", "public_origin": ORIGIN, **auth}
    if provider is not None:
        stated = {"oidc_issuer": provider.issuer, "oidc_client_id": CLIENT_ID, **stated}
    settings = auth_settings_from(stated)
    identity = replace(identity_in(directory, periods=periods), host_name=settings.public_host)
    if settings.password_login == "break_glass":
        identity = replace(
            identity, password_logins=frozenset(login.casefold() for login in settings.break_glass_logins),
        )
    access = with_the_policy_engine(AccessRuntime(
        sso=(
            SingleSignOn(settings, client_secret=CLIENT_SECRET, http={"transport": provider.transport()})
            if provider is not None else None
        ),
        oauth=_authorization_server(settings, identity, client_documents),
        spaces=spaces,
        entity_types=entity_types,
        served=served,
        mailer=mailer or NoMailer(),
        settings=settings,
        networks=ClientNetworks.of(accepted=settings.client_networks, proxies=settings.trusted_proxies),
        identity=identity,
        engagement=ENGAGEMENT,
        decision_log=SqliteDecisionLog(directory / "identity" / "access-decisions.sqlite3"),
    ), deployment_policies=deployment_policies, activations=activations)
    assert settings.public_origin is not None
    return ServedAccounts(
        app=_build_app(access=access), identity=identity, access=access, origin=settings.public_origin,
    )


def out_of_the_way_of_the_limits(served: ServedAccounts) -> ServedAccounts:
    """`served`, with request limits no test drives into by accident: for a module whose one principal walks
    every operation of the manifest within a minute and asks about something else. What the limits do is
    asked by `test_a_burst_is_throttled_per_principal`."""
    install_rate_limits(served.app, RateLimits(
        LimitsSettings(
            2, heavy_per_minute=10_000, writes_per_minute=10_000, account_writes_per_minute=10_000,
            address_sign_ins_per_minute=10_000, sign_ins_per_minute=10_000,
        ),
        InProcessCounters(),
    ))
    return served
