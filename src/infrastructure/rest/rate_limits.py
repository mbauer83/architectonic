"""How much one caller may ask at once and in a minute, where accounts are served.

What is limited is read from the operation catalog and the operation's route-policy row:

* a **heavy** operation is one the catalog declares `heavy` (`operations.entry.Cost`), on REST and MCP alike.
  Per principal, at most `limits.heavy_in_flight` run at once and `limits.heavy_per_minute` start in a minute;
* a **write** is one whose row names a mutation domain, or, for an operation served only on MCP, one the
  catalog does not call a read. Per credential — a token, or the session of a browser login — at most
  `limits.writes_per_minute` are made in a minute, and per account, over all its credentials together, at most
  `limits.account_writes_per_minute`, so that several credentials do not multiply one account's writes.

A step of signing in made by nobody has no principal; it is counted per client address and over every address
by `admit_before_sign_in`, which `backend.limits_before_sign_in` applies to the operations whose row is
`sign_in` and to the authorization server's sign-in endpoints alike.

An operation that is both counts against both, and is refused without spending either when one of them refuses
it. A refusal is `429 rate_limited` with `Retry-After` on REST, and the same code in band on MCP.

A backend that serves no accounts installs no limits: the one local user is never refused. System
administrators are limited like everyone else.

The counts are kept behind a port (`access.request_counters.RequestCounters`). The adapter wired in keeps them
in this process (`rest.request_counters.InProcessCounters`, whose clock is injectable): a backend counts its own
requests, and a shared counter store would plug in at the port without this module's callers changing.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any, get_args

from fastapi import Request

from src.application.access.request_counters import AtOnce, Claim, Rate, RequestCounters
from src.application.operations.entry import Operation
from src.config.limits_settings import LimitsSettings, limits_settings
from src.domain.identity.principal import Principal, SessionCredential, TokenCredential
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.errors import ApiError, LimitName, RateLimitedDetails
from src.infrastructure.rest.dependencies import principal_of
from src.infrastructure.rest.request_counters import InProcessCounters
from src.infrastructure.rest.route_policy import BY_KEY, BY_OPERATION, RouteRow

_LIMITS: dict[str, LimitName] = {name: name for name in get_args(LimitName)}

_STATE_KEY = "rate_limits"


@dataclass(frozen=True, slots=True)
class Demand:
    """What one request asks of the limits."""

    heavy: bool
    write: bool


NOTHING = Demand(heavy=False, write=False)


def demand_of_row(row: RouteRow) -> Demand:
    """What a request of `row`'s operation asks of its principal's limits. A public operation — logging in,
    reached by nobody — asks nothing of them: it has no principal to count against, and where it is a step of
    signing in it is counted before sign-in instead (`admit_before_sign_in`)."""
    if row.gate == "public":
        return NOTHING
    return Demand(heavy=row.operation.cost == "heavy", write=row.mutation_domain != "none")


def demand_of_operation(operation: Operation) -> Demand:
    """What a call of `operation` asks: its route-policy row's demand. An operation served only on MCP has no
    row; it is heavy as the catalog declares it, and a write when the catalog says it changes something."""
    row = BY_OPERATION.get(operation.operation_id)
    if row is not None:
        return demand_of_row(row)
    return Demand(heavy=operation.cost == "heavy", write=operation.action != "read")


@dataclass(frozen=True, slots=True)
class RateLimited:
    """A request refused for the limit it met, and how long until asking again could succeed."""

    limit: LimitName
    retry_after_seconds: int

    @property
    def message(self) -> str:
        return f"Too many requests; try again in {self.retry_after_seconds} s."

    def api_error(self) -> ApiError:
        details = RateLimitedDetails(limit=self.limit, retry_after_seconds=self.retry_after_seconds)
        headers = {"Retry-After": str(self.retry_after_seconds)}
        return ApiError(429, "rate_limited", self.message, details, headers=headers)


@dataclass
class Held:
    """An admitted request's hold on its principal's in-flight count, released once when it ends."""

    _release: Callable[[], None] | None = None

    def __enter__(self) -> Held:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None,
    ) -> None:
        self.release()

    def release(self) -> None:
        release, self._release = self._release, None
        if release is not None:
            release()


@dataclass
class RateLimits:
    """The limits, decided here and counted in `counters` (`access.request_counters`): this limiter says what a
    request claims, and the counters take all of it or none."""

    settings: LimitsSettings
    counters: RequestCounters

    def admit(self, principal: Principal, demand: Demand) -> Held | RateLimited:
        """Admit a request of `principal` asking `demand`, holding what it takes until the hold is released;
        or the limit it meets, having taken nothing."""
        return self._taking(self._claims(principal, demand))

    def admit_before_sign_in(self, address: str | None) -> Held | RateLimited:
        """Admit a step of signing in made by nobody from client `address`, counted against it and against every
        address together; or the limit it meets, having taken nothing."""
        return self._taking([
            Rate(
                "address_sign_ins_per_minute", f"sign-in:{address or 'unknown'}",
                self.settings.address_sign_ins_per_minute,
            ),
            Rate("sign_ins_per_minute", "sign-in", self.settings.sign_ins_per_minute),
        ])

    def _taking(self, claims: list[Claim]) -> Held | RateLimited:
        if not claims:
            return Held()
        refused = self.counters.take(claims)
        if refused is not None:
            return RateLimited(_LIMITS[refused.claim.limit], refused.wait_seconds)
        held = [claim for claim in claims if isinstance(claim, AtOnce)]
        if not held:
            return Held()

        def release() -> None:
            for claim in held:
                self.counters.release(claim)

        return Held(release)

    def _claims(self, principal: Principal, demand: Demand) -> list[Claim]:
        settings, claims = self.settings, list[Claim]()
        if demand.heavy:
            claims.append(AtOnce("heavy_in_flight", f"in-flight:{principal.id}", settings.heavy_in_flight))
            claims.append(Rate("heavy_per_minute", f"heavy:{principal.id}", settings.heavy_per_minute))
        if demand.write:
            claims.append(Rate("writes_per_minute", _credential_key(principal), settings.writes_per_minute))
            claims.append(Rate(
                "account_writes_per_minute", f"account:{principal.id}", settings.account_writes_per_minute,
            ))
        return claims


def _credential_key(principal: Principal) -> str:
    """What a write is counted against: the token, or the session of a browser login."""
    match principal.credential:
        case TokenCredential(token_id=token_id):
            return f"token:{token_id}"
        case SessionCredential(session_ref=ref):
            return f"session:{ref}"
        case _:
            return f"principal:{principal.id}"


def rate_limits_for(access: AccessRuntime) -> RateLimits | None:
    """The limits a backend with `access` holds requests to: the configured ones where accounts are served,
    none where they are not."""
    return RateLimits(limits_settings(), InProcessCounters()) if access.settings.required else None


def install_rate_limiting(app: Any, access: AccessRuntime) -> None:
    """Hold `app` to the limits a backend with `access` has, and declare their refusal in its document."""
    install_rate_limits(app, rate_limits_for(access))
    install_rate_limit_responses(app)


def install_rate_limits(app: Any, limits: RateLimits | None) -> None:
    setattr(app.state, _STATE_KEY, limits)


def rate_limits_of(app: Any) -> RateLimits | None:
    limits: RateLimits | None = getattr(app.state, _STATE_KEY, None)
    return limits


#: What the document says of a limited operation's 429.
_REFUSAL = (
    "`rate_limited`: where accounts are served, the caller — or, before sign-in, its client address or every "
    "address together — is over a limit of the `limits:` settings for this operation; `Retry-After` and the "
    "details say when to ask again"
)


def install_rate_limit_responses(app: Any) -> None:
    """Make `app.openapi()` declare `429 rate_limited` on every operation a limit applies to, as its row says,
    and on no other. Added to the finished document, because the statuses a row implies are not the
    decorator's to state."""
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            app.openapi_schema = with_rate_limit_responses(generate())
        return app.openapi_schema  # type: ignore[no-any-return]

    app.openapi = openapi


def with_rate_limit_responses(document: dict[str, Any]) -> dict[str, Any]:
    for template, operations in document.get("paths", {}).items():
        for method, operation in operations.items():
            row = BY_KEY.get((method.upper(), template))
            if row is None or (demand_of_row(row) == NOTHING and not row.sign_in):
                continue
            operation.setdefault("responses", {}).setdefault("429", {
                "description": _REFUSAL,
                "headers": {"Retry-After": {
                    "description": "Seconds to wait before asking again", "schema": {"type": "integer"},
                }},
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorEnvelope"}}},
            })
    return document


async def hold_to_rate_limits(request: Request) -> AsyncIterator[None]:
    """Refuse a request of an operation its principal is over the limit for, or hold its place until it ends.

    Installed on the application beside the enforcement dependency, which is where both the operation and
    the principal are known; it runs after the decision, so a refused request takes nothing.
    """
    limits = rate_limits_of(request.app)
    row = BY_KEY.get((request.method, getattr(request.scope.get("route"), "path", "")))
    principal = principal_of(request)
    if limits is None or row is None or principal is None:
        yield
        return
    admitted = limits.admit(principal, demand_of_row(row))
    if isinstance(admitted, RateLimited):
        raise admitted.api_error()
    with admitted:
        yield
