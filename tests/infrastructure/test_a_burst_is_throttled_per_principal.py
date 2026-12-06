"""A burst above the limit is throttled per principal (acceptance 9.1): heavy operations per principal, writes
per token, on REST and on MCP alike, and nothing at all where accounts are not served.

Old behaviour: no limit. One principal could run any number of graph traversals and renders at once, and one
token could write as fast as the write queue took it.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from src.application.access.request_counters import AtOnce, Claim, Rate, Refused
from src.application.identity.tokens import mint_token
from src.config import settings
from src.config.limits_settings import LimitsSettings, LimitsSettingsInvalid, limits_settings, limits_settings_from
from src.domain.identity.principal import LOCAL_USER, Principal, PrincipalId, SessionCredential, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest import rate_limits
from src.infrastructure.rest.rate_limits import (
    Demand,
    Held,
    RateLimited,
    RateLimits,
    install_rate_limits,
    rate_limits_of,
)
from src.infrastructure.rest.request_counters import InProcessCounters
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from src.infrastructure.rest.routers.connections import neighbor_routes
from tests.infrastructure.test_every_operation_is_decided_for_its_principal import _context, _principal_of
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

DEFAULTS = LimitsSettings(
    heavy_in_flight=2, heavy_per_minute=30, writes_per_minute=120, account_writes_per_minute=300,
    address_sign_ins_per_minute=60, sign_ins_per_minute=180,
)
_HEAVY = Demand(heavy=True, write=False)
_WRITE = Demand(heavy=False, write=True)
_NEIGHBOURS = "/api/entities/x/neighbors"
_WRITING = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)


@dataclass
class Clock:
    now: float = 1000.0

    def __call__(self) -> float:
        return self.now


def _principal(name: str, credential: Any = None) -> Principal:
    return Principal(PrincipalId(name), credential or SessionCredential(f"session-of-{name}"))


def _token_principal(name: str, token_id: str) -> Principal:
    return Principal(PrincipalId(name), TokenCredential(token_id, "agent", _WRITING))


def _limited(served: ServedAccounts) -> tuple[RateLimits, Clock]:
    clock = Clock()
    limits = RateLimits(DEFAULTS, InProcessCounters(clock))
    install_rate_limits(served.app, limits)
    return limits, clock


def _bearer(served: ServedAccounts, login: str) -> dict[str, str]:
    holder = account(served.identity, login)
    minted = mint_token(served.identity, holder.id, name="agent", scope=_WRITING, now=NOW)
    return {"Authorization": f"Bearer {minted.text}"}


class TestTheSettings:
    def test_the_defaults_load(self) -> None:
        assert limits_settings_from({}) == DEFAULTS

    def test_a_document_without_the_section_gives_the_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: {})

        assert limits_settings() == DEFAULTS

    def test_a_stated_limit_is_read(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: {"limits": {"writes_per_minute": 600}})

        assert limits_settings().writes_per_minute == 600

    @pytest.mark.parametrize(
        "stated", [{"heavy_in_flight": 0}, {"heavy_per_minute": "30"}, {"writes_per_minute": True}],
    )
    def test_a_value_that_is_no_limit_is_refused(self, stated: dict[str, object]) -> None:
        with pytest.raises(LimitsSettingsInvalid):
            limits_settings_from(stated)

    def test_a_misspelt_limit_is_refused_by_name(self) -> None:
        with pytest.raises(LimitsSettingsInvalid, match="writes_per_minute"):
            limits_settings_from({"write_per_minute": 10})

    def test_the_page_documents_each_limit_with_its_default(self) -> None:
        page = (Path(__file__).resolve().parents[2] / "docs" / "reference" / "configuration.md").read_text()

        for key, value in _fields(DEFAULTS):
            assert f"| `limits.{key}` | `{value}` |" in page


def _fields(limits: LimitsSettings) -> list[tuple[str, int]]:
    return [(name, getattr(limits, name)) for name in LimitsSettings.__slots__]  # type: ignore[attr-defined]


class TestTheLimiter:
    def test_a_third_heavy_operation_at_once_is_refused_and_another_principal_is_served(self) -> None:
        limits = RateLimits(DEFAULTS, InProcessCounters(Clock()))
        ada, grace = _principal("ada"), _principal("grace")

        first, second = limits.admit(ada, _HEAVY), limits.admit(ada, _HEAVY)
        third = limits.admit(ada, _HEAVY)

        assert isinstance(first, Held) and isinstance(second, Held)
        assert third == RateLimited("heavy_in_flight", 1)
        assert isinstance(limits.admit(grace, _HEAVY), Held)
        first.release()
        assert isinstance(limits.admit(ada, _HEAVY), Held)

    def test_a_hold_is_released_once(self) -> None:
        limits = RateLimits(DEFAULTS, InProcessCounters(Clock()))
        ada = _principal("ada")
        held = limits.admit(ada, _HEAVY)
        assert isinstance(held, Held)
        limits.admit(ada, _HEAVY)

        held.release()
        held.release()

        assert isinstance(limits.admit(ada, _HEAVY), Held)
        assert isinstance(limits.admit(ada, _HEAVY), RateLimited)

    def test_thirty_heavy_operations_a_minute_and_then_a_wait(self) -> None:
        clock = Clock()
        limits = RateLimits(DEFAULTS, InProcessCounters(clock))
        ada = _principal("ada")

        for _ in range(30):
            held = limits.admit(ada, _HEAVY)
            assert isinstance(held, Held)
            held.release()

        assert limits.admit(ada, _HEAVY) == RateLimited("heavy_per_minute", 2)
        clock.now += 2
        assert isinstance(limits.admit(ada, _HEAVY), Held)

    def test_the_121st_write_of_a_minute_is_refused_and_another_token_is_served(self) -> None:
        clock = Clock()
        limits = RateLimits(DEFAULTS, InProcessCounters(clock))
        first, second = _token_principal("ada", "tok-1"), _token_principal("ada", "tok-2")

        admitted = [limits.admit(first, _WRITE) for _ in range(120)]

        assert all(isinstance(held, Held) for held in admitted)
        assert limits.admit(first, _WRITE) == RateLimited("writes_per_minute", 1)
        assert isinstance(limits.admit(second, _WRITE), Held)
        clock.now += 60
        assert isinstance(limits.admit(first, _WRITE), Held)

    def test_an_account_is_held_to_its_ceiling_over_all_its_credentials(self) -> None:
        limits = RateLimits(
            replace(DEFAULTS, writes_per_minute=2, account_writes_per_minute=3), InProcessCounters(Clock()),
        )
        first, second = _token_principal("ada", "t1"), _token_principal("ada", "t2")

        assert all(isinstance(limits.admit(who, _WRITE), Held) for who in (first, first, second))
        assert limits.admit(second, _WRITE) == RateLimited("account_writes_per_minute", 20)
        assert isinstance(limits.admit(_token_principal("grace", "t3"), _WRITE), Held)

    def test_writes_are_counted_per_session_for_a_browser(self) -> None:
        limits = RateLimits(replace(DEFAULTS, writes_per_minute=1), InProcessCounters(Clock()))

        assert isinstance(limits.admit(_principal("ada", SessionCredential("one")), _WRITE), Held)
        assert isinstance(limits.admit(_principal("ada", SessionCredential("one")), _WRITE), RateLimited)
        assert isinstance(limits.admit(_principal("ada", SessionCredential("two")), _WRITE), Held)

    def test_a_refused_request_takes_nothing(self) -> None:
        limits = RateLimits(
            replace(DEFAULTS, writes_per_minute=1, account_writes_per_minute=300), InProcessCounters(Clock()),
        )
        ada = _principal("ada")
        assert isinstance(limits.admit(ada, _WRITE), Held)

        for _ in range(5):
            assert isinstance(limits.admit(ada, Demand(heavy=True, write=True)), RateLimited)

        held = [limits.admit(ada, _HEAVY), limits.admit(ada, _HEAVY)]
        assert all(isinstance(hold, Held) for hold in held), "the refused heavy writes held no place"

    def test_an_operation_that_is_neither_is_never_limited(self) -> None:
        limits = RateLimits(LimitsSettings(1, 1, 1, 1, 1, 1), InProcessCounters(Clock()))

        assert all(isinstance(limits.admit(LOCAL_USER, Demand(False, False)), Held) for _ in range(10))

    def test_what_counts_is_read_from_the_row_and_the_catalog(self) -> None:
        heavy = {row.operation_id for row in ROUTE_POLICY if rate_limits.demand_of_row(row).heavy}
        writes = {row.operation_id for row in ROUTE_POLICY if rate_limits.demand_of_row(row).write}

        assert "connections_read_entity_neighbors" in heavy and "entities_create_entity" not in heavy
        assert "entities_create_entity" in writes and "entities_list_entities" not in writes
        assert heavy == {row.operation_id for row in ROUTE_POLICY if row.operation.cost == "heavy"}
        assert "access_open_session" not in writes, "logging in is public, and bounded by its own failure limit"


class _Neighbourhood:
    """The heavy read's handler, made to hold its first `held` callers until released."""

    def __init__(self, held: int) -> None:
        self._held = held
        self._lock = threading.Lock()
        self.entered = threading.Semaphore(0)
        self.release = threading.Event()

    def __call__(self, *_args: Any, **_kwargs: Any) -> dict[str, object]:
        with self._lock:
            holding = self._held > 0
            self._held -= 1
        if holding:
            self.entered.release()
            assert self.release.wait(10)
        return {"traversal": "derived", "neighbors": []}


def _log_in(served: ServedAccounts, login: str) -> dict[str, str]:
    account(served.identity, login)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return {"Cookie": "; ".join(f"{name}={value}" for name, value in browser.cookies.items())}


@dataclass
class _FakeCounters:
    """A counter store that is not this process's: it records what it is asked and answers as told."""

    refuse: Refused | None = None
    taken: list[list[Claim]] = field(default_factory=list)
    released: list[AtOnce] = field(default_factory=list)

    def take(self, claims: Sequence[Claim]) -> Refused | None:
        self.taken.append(list(claims))
        return self.refuse

    def release(self, claim: AtOnce) -> None:
        self.released.append(claim)


class TestThroughThePort:
    """The limiter keeps no counts of its own: what it decides reaches whichever counters are plugged in."""

    def test_a_heavy_write_claims_its_places_and_rates_and_gives_back_its_place_when_it_ends(self) -> None:
        counters = _FakeCounters()
        limits = RateLimits(DEFAULTS, counters)
        ada = _token_principal("ada", "t1")

        held = limits.admit(ada, Demand(heavy=True, write=True))

        assert isinstance(held, Held)
        assert counters.taken == [[
            AtOnce("heavy_in_flight", "in-flight:ada", 2),
            Rate("heavy_per_minute", "heavy:ada", 30),
            Rate("writes_per_minute", "token:t1", 120),
            Rate("account_writes_per_minute", "account:ada", 300),
        ]]
        assert counters.released == []
        held.release()
        held.release()
        assert counters.released == [AtOnce("heavy_in_flight", "in-flight:ada", 2)]

    def test_the_claim_the_counters_refuse_is_the_limit_the_caller_is_told_of(self) -> None:
        counters = _FakeCounters(refuse=Refused(Rate("writes_per_minute", "token:t1", 120), 7))

        refused = RateLimits(DEFAULTS, counters).admit(_token_principal("ada", "t1"), _WRITE)

        assert refused == RateLimited("writes_per_minute", 7)
        assert counters.released == []

    def test_a_request_that_asks_nothing_does_not_reach_the_counters(self) -> None:
        counters = _FakeCounters()

        assert isinstance(RateLimits(DEFAULTS, counters).admit(LOCAL_USER, Demand(False, False)), Held)
        assert counters.taken == []


class TestOverRest:
    def test_the_third_of_a_burst_of_heavy_requests_is_refused_while_another_principal_is_served(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        served = serving_accounts(tmp_path)
        _limited(served)
        ada, grace = _log_in(served, "ada"), _log_in(served, "grace")
        handler = _Neighbourhood(held=2)
        monkeypatch.setattr(neighbor_routes, "_neighbourhood", handler)

        async def burst() -> list[httpx.Response]:
            transport = httpx.ASGITransport(app=served.app, client=("10.20.1.5", 50000))
            async with httpx.AsyncClient(transport=transport, base_url=served.origin) as client:
                running = [asyncio.create_task(client.get(_NEIGHBOURS, headers=ada)) for _ in range(2)]
                for _ in range(2):
                    await asyncio.to_thread(handler.entered.acquire, True, 10)
                third = await client.get(_NEIGHBOURS, headers=ada)
                other = await client.get(_NEIGHBOURS, headers=grace)
                handler.release.set()
                return [*(await asyncio.gather(*running)), third, other]

        first, second, third, other = asyncio.run(burst())

        assert (first.status_code, second.status_code, other.status_code) == (200, 200, 200), other.text
        assert third.status_code == 429, third.text
        assert third.headers["Retry-After"] == "1"
        assert third.json()["detail"]["code"] == "rate_limited"
        assert third.json()["detail"]["details"] == {"limit": "heavy_in_flight", "retry_after_seconds": 1}
        assert third.json()["detail"]["message"] == "Too many requests; try again in 1 s."

    def test_the_121st_write_of_a_minute_on_one_token_is_refused_and_another_token_is_served(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path)
        _limited(served)
        first, second = _bearer(served, "ada"), _bearer(served, "grace")
        client = served.client()

        statuses = [client.post("/api/entities", json={}, headers=first).status_code for _ in range(120)]
        refused = client.post("/api/entities", json={}, headers=first)

        assert 429 not in statuses and 403 not in statuses
        assert refused.status_code == 429, refused.text
        assert refused.json()["detail"]["details"]["limit"] == "writes_per_minute"
        assert int(refused.headers["Retry-After"]) >= 1
        assert client.post("/api/entities", json={}, headers=second).status_code != 429

    def test_an_account_writing_through_several_tokens_meets_its_own_ceiling(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        install_rate_limits(served.app, RateLimits(
            replace(DEFAULTS, writes_per_minute=2, account_writes_per_minute=3), InProcessCounters(Clock()),
        ))
        ada = account(served.identity, "ada")
        first, second = (
            {"Authorization": f"Bearer {mint_token(served.identity, ada.id, name=name, scope=_WRITING, now=NOW).text}"}
            for name in ("agent", "second agent")
        )
        other = _bearer(served, "grace")
        client = served.client()

        statuses = [client.post("/api/entities", json={}, headers=token).status_code
                    for token in (first, first, second)]
        refused = client.post("/api/entities", json={}, headers=second)

        assert 429 not in statuses and 403 not in statuses
        assert refused.status_code == 429, refused.text
        assert refused.json()["detail"]["details"]["limit"] == "account_writes_per_minute"
        assert int(refused.headers["Retry-After"]) >= 1
        assert client.post("/api/entities", json={}, headers=other).status_code != 429

    def test_a_backend_without_accounts_installs_no_limits(self) -> None:
        app = _build_app()

        assert rate_limits_of(app) is None

    def test_a_backend_serving_accounts_installs_the_configured_ones(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)

        installed = rate_limits_of(served.app)

        assert installed is not None and installed.settings == limits_settings()

    def test_under_auth_none_neither_limit_applies(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # The tightest limits there are, were they installed.
        monkeypatch.setattr(rate_limits, "limits_settings", lambda: LimitsSettings(1, 1, 1, 1, 1, 1))
        monkeypatch.setattr(neighbor_routes, "_neighbourhood", _Neighbourhood(held=0))
        client = TestClient(_build_app(), base_url="http://localhost:8000")
        heavy = [client.get(_NEIGHBOURS).status_code for _ in range(5)]
        writes = [client.post("/api/entities", json={}).status_code for _ in range(5)]

        assert heavy == [200] * 5
        assert 429 not in writes and 421 not in writes

    def test_the_document_declares_429_on_the_limited_operations_only(self, tmp_path: Path) -> None:
        document = serving_accounts(tmp_path).app.openapi()

        assert "429" in document["paths"]["/api/entities/{artifact_id}/neighbors"]["get"]["responses"]
        assert "429" in document["paths"]["/api/entities"]["post"]["responses"]
        assert "429" not in document["paths"]["/api/entities"]["get"]["responses"]


def _refusal(result: Any) -> dict[str, Any] | None:
    if not isinstance(result, dict) or not result.get("isError"):
        return None
    refused: dict[str, Any] = yaml.safe_load(result["content"][0]["text"])["error"]
    return refused


class TestOverMcp:
    #: A tool carried over REST too, and one served only on MCP, which is heavy because the catalog says so.
    @pytest.mark.parametrize(("tool", "arguments"), [
        ("artifact_query_find_neighbors", {"entity_id": "x"}),
        ("artifact_verify", {}),
    ])
    def test_a_third_heavy_call_at_once_is_refused_in_band_and_another_principal_is_served(
        self, tmp_path: Path, tool: str, arguments: dict[str, Any],
    ) -> None:
        served = serving_accounts(tmp_path)
        _limited(served)
        ada = _principal_of(served, _bearer(served, "ada"))
        grace = _principal_of(served, _bearer(served, "grace"))
        params = {"name": tool, "arguments": arguments}

        async def scenario() -> list[Any]:
            release = asyncio.Event()

            async def held(_ctx: Any) -> dict[str, Any]:
                await release.wait()
                return {"content": []}

            async def answered(_ctx: Any) -> dict[str, Any]:
                return {"content": []}

            running = [
                asyncio.create_task(enforce_tool_access(_context(served, "tools/call", ada, params), held))
                for _ in range(2)
            ]
            await asyncio.sleep(0)
            third = await enforce_tool_access(_context(served, "tools/call", ada, params), answered)
            other = await enforce_tool_access(_context(served, "tools/call", grace, params), answered)
            release.set()
            return [*(await asyncio.gather(*running)), third, other]

        first, second, third, other = asyncio.run(scenario())

        assert _refusal(first) is None and _refusal(second) is None and _refusal(other) is None
        assert _refusal(third) == {
            "code": "rate_limited", "path": "", "message": "Too many requests; try again in 1 s.",
            "details": {"limit": "heavy_in_flight", "retry_after_seconds": 1},
        }

    def test_the_121st_write_call_on_one_token_is_refused_in_band_and_another_token_is_served(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path)
        _limited(served)
        first = _principal_of(served, _bearer(served, "ada"))
        second = _principal_of(served, _bearer(served, "grace"))
        params = {"name": "artifact_create_entity", "arguments": {}}

        async def answered(_ctx: Any) -> dict[str, Any]:
            return {"content": []}

        def call(principal: Any) -> Any:
            return asyncio.run(enforce_tool_access(_context(served, "tools/call", principal, params), answered))

        assert all(_refusal(call(first)) is None for _ in range(120))
        refused = _refusal(call(first))
        assert refused is not None and refused["code"] == "rate_limited"
        assert refused["details"]["limit"] == "writes_per_minute"
        assert _refusal(call(second)) is None

    def test_a_tool_served_only_on_mcp_is_a_write_by_its_catalog_action(self) -> None:
        from src.application.operations import CATALOG

        assert rate_limits.demand_of_operation(CATALOG.by_tool["artifact_group"]) == _WRITE
        assert rate_limits.demand_of_operation(CATALOG.by_tool["artifact_get_operation"]) == Demand(False, False)

    def test_a_tool_served_only_on_mcp_is_heavy_as_the_catalog_declares_it(self) -> None:
        from src.application.operations import CATALOG

        assert rate_limits.demand_of_operation(CATALOG.by_tool["artifact_query_viewpoint"]) == Demand(True, False)
        assert rate_limits.demand_of_operation(CATALOG.by_tool["artifact_bulk_write"]) == Demand(True, True)
        assert rate_limits.demand_of_operation(CATALOG.by_tool["assurance_stpa_complete"]) == Demand(True, False)
