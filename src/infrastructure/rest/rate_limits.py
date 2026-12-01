"""How much one caller may ask at once and in a minute, where accounts are served.

What is limited is read from the operation catalog and the operation's route-policy row:

* a **heavy** operation is one the catalog declares `heavy` (`operations.entry.Cost`), on REST and MCP alike.
  Per principal, at most `limits.heavy_in_flight` run at once and `limits.heavy_per_minute` start in a minute;
* a **write** is one whose row names a mutation domain, or, for an operation served only on MCP, one the
  catalog does not call a read. Per credential — a token, or the session of a browser login — at most
  `limits.writes_per_minute` are made in a minute.

An operation that is both counts against both, and is refused without spending either when one of them refuses
it. A refusal is `429 rate_limited` with `Retry-After` on REST, and the same code in band on MCP.

A backend that serves no accounts installs no limits: the one local user is never refused. System
administrators are limited like everyone else.

The counts are kept in this process, in a token bucket per key that refills evenly over the minute and an
in-flight count per principal. The clock is injectable, so a test states the time rather than waiting for it.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Literal

from fastapi import Request

from src.application.operations.entry import Operation
from src.config.limits_settings import LimitsSettings, limits_settings
from src.domain.identity.principal import Principal, SessionCredential, TokenCredential
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.errors import ApiError, RateLimitedDetails
from src.infrastructure.rest.dependencies import principal_of
from src.infrastructure.rest.route_policy import BY_KEY, BY_OPERATION, RouteRow

LimitName = Literal["heavy_in_flight", "heavy_per_minute", "writes_per_minute"]

_STATE_KEY = "rate_limits"
#: Above this many keys, the ones that would be full again and hold nothing in flight are forgotten.
_KEYS_KEPT = 4096
_MINUTE = 60.0


@dataclass(frozen=True, slots=True)
class Demand:
    """What one request asks of the limits."""

    heavy: bool
    write: bool


NOTHING = Demand(heavy=False, write=False)


def demand_of_row(row: RouteRow) -> Demand:
    """What a request of `row`'s operation asks. A public operation — logging in, reached by nobody — asks
    nothing: it is bounded by its own failure limit, and has no principal to count against."""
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


@dataclass(slots=True)
class _Bucket:
    tokens: float
    at: float

    def refilled(self, now: float, per_minute: int) -> float:
        return min(float(per_minute), self.tokens + (now - self.at) * per_minute / _MINUTE)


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
    settings: LimitsSettings
    clock: Callable[[], float] = time.monotonic
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _in_flight: dict[str, int] = field(default_factory=dict)
    _heavy: dict[str, _Bucket] = field(default_factory=dict)
    _writes: dict[str, _Bucket] = field(default_factory=dict)

    def admit(self, principal: Principal, demand: Demand) -> Held | RateLimited:
        """Admit a request of `principal` asking `demand`, holding what it takes until the hold is released;
        or the limit it meets, having taken nothing."""
        if not (demand.heavy or demand.write):
            return Held()
        heavy_key, write_key = str(principal.id), _credential_key(principal)
        settings = self.settings
        with self._lock:
            now = self.clock()
            if demand.heavy:
                if self._in_flight.get(heavy_key, 0) >= settings.heavy_in_flight:
                    return RateLimited("heavy_in_flight", 1)
                if (wait := _wait(self._heavy.get(heavy_key), now, settings.heavy_per_minute)) is not None:
                    return RateLimited("heavy_per_minute", wait)
            if demand.write:
                if (wait := _wait(self._writes.get(write_key), now, settings.writes_per_minute)) is not None:
                    return RateLimited("writes_per_minute", wait)
            self._forget_the_idle(now)
            if demand.write:
                _take(self._writes, write_key, now, settings.writes_per_minute)
            if not demand.heavy:
                return Held()
            _take(self._heavy, heavy_key, now, settings.heavy_per_minute)
            self._in_flight[heavy_key] = self._in_flight.get(heavy_key, 0) + 1
        return Held(lambda: self._done(heavy_key))

    def _done(self, key: str) -> None:
        with self._lock:
            left = self._in_flight.get(key, 0) - 1
            if left > 0:
                self._in_flight[key] = left
            else:
                self._in_flight.pop(key, None)

    def _forget_the_idle(self, now: float) -> None:
        """Keep the tables bounded: a bucket that would be full again remembers nothing worth keeping."""
        for table, per_minute in ((self._heavy, self.settings.heavy_per_minute),
                                  (self._writes, self.settings.writes_per_minute)):
            if len(table) <= _KEYS_KEPT:
                continue
            for key in [key for key, bucket in table.items()
                        if bucket.refilled(now, per_minute) >= per_minute and key not in self._in_flight]:
                del table[key]


def _credential_key(principal: Principal) -> str:
    """What a write is counted against: the token, or the session of a browser login."""
    match principal.credential:
        case TokenCredential(token_id=token_id):
            return f"token:{token_id}"
        case SessionCredential(session_ref=ref):
            return f"session:{ref}"
        case _:
            return f"principal:{principal.id}"


def _wait(bucket: _Bucket | None, now: float, per_minute: int) -> int | None:
    """Whole seconds until `bucket` holds one request again; None where it holds one now."""
    if bucket is None:
        return None
    tokens = bucket.refilled(now, per_minute)
    if tokens >= 1:
        return None
    return max(1, math.ceil((1 - tokens) * _MINUTE / per_minute))


def _take(table: dict[str, _Bucket], key: str, now: float, per_minute: int) -> None:
    bucket = table.get(key)
    tokens = float(per_minute) if bucket is None else bucket.refilled(now, per_minute)
    table[key] = _Bucket(tokens - 1, now)


def rate_limits_for(access: AccessRuntime) -> RateLimits | None:
    """The limits a backend with `access` holds requests to: the configured ones where accounts are served,
    none where they are not."""
    return RateLimits(limits_settings()) if access.settings.required else None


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
    "`rate_limited`: where accounts are served, the caller is over a limit of the `limits:` settings for this "
    "operation; `Retry-After` and the details say when to ask again"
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
            if row is None or demand_of_row(row) == NOTHING:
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
