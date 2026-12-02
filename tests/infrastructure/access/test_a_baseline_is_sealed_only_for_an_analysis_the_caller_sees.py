"""A baseline is sealed for an analysis only by a caller who may see that analysis.

Old behaviour: `POST /api/assurance/baselines` and `assurance_seal_baseline` sealed a baseline for any
`analysis_id` named, so a writer of one engagement could seal baselines against another engagement's analysis,
or one above their clearance, and learn from the answer that it existed. Now such an analysis is not found
(404 over REST, `not_found` over MCP), as creating a node in it is; nothing is sealed.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.domain.identity.principal import Principal, SessionCredential
from src.infrastructure.backend.authentication import PRINCIPAL_KEY
from src.infrastructure.mcp import mcp_assurance_server
from src.infrastructure.mcp.operation_server import enforce_tool_access
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"


@pytest.fixture()
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Any, Any]]:
    """The store and a real archive over it, with one entry so that a baseline has a head to seal."""
    from src.infrastructure.assurance._archive import SQLCipherAssuranceArchive
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        log = SQLCipherAssuranceArchive(opened._thread_conn_or_none)  # noqa: SLF001
        log.append("CREATE_ANALYSIS", payload={})
        bundle = SimpleNamespace(
            store=opened, archive=log, snapshot_store=None, vex_store=None,
            store_backend="sqlcipher", signals_backend="sqlcipher", archive_backend="standard",
        )
        monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: bundle)
        yield opened, log


@pytest.fixture()
def served(tmp_path: Path) -> Iterator[ServedAccounts]:
    for name in (ENGAGEMENT, OTHER):
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(ENGAGEMENT, None), (OTHER, None)],
    )
    _served.serve_none()


def _sealed_over_rest(served: ServedAccounts, analysis_id: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "ada").status_code == 200
    return browser.post("/api/assurance/baselines", json={"analysis_id": analysis_id}, headers=served.page_headers)


def _sealed_over_mcp(served: ServedAccounts, holder: Any, analysis_id: str) -> dict[str, Any]:
    arguments = {"analysis_id": analysis_id}
    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": "assurance_seal_baseline", "arguments": arguments}, request_id=1,
        request=request,
    )
    entry = mcp_assurance_server.mcp_assurance_write._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name="assurance_seal_baseline", arguments=arguments))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return dict(wire.get("structuredContent") or {})


def _analyses(store: Any) -> dict[str, str]:
    return {
        "here": store.create_analysis("Here", "CAST", tlp=TLP_AMBER, engagement=ENGAGEMENT),
        "elsewhere": store.create_analysis("Elsewhere", "CAST", tlp=TLP_AMBER, engagement=OTHER),
        "above": store.create_analysis("Above", "CAST", tlp=TLP_RED, engagement=ENGAGEMENT),
    }


@pytest.mark.parametrize("which", ["elsewhere", "above"])
def test_an_analysis_the_caller_may_not_see_is_not_found_over_rest(
    served: ServedAccounts, archive: tuple[Any, Any], which: str,
) -> None:
    store, log = archive
    analysis = _analyses(store)[which]
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

    refused = _sealed_over_rest(served, analysis)

    assert refused.status_code == 404, refused.text
    assert analysis not in refused.text
    assert log.list_baselines() == []


@pytest.mark.parametrize("which", ["elsewhere", "above"])
def test_an_analysis_the_caller_may_not_see_is_not_found_over_mcp(
    served: ServedAccounts, archive: tuple[Any, Any], which: str,
) -> None:
    store, log = archive
    analysis = _analyses(store)[which]
    ada = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

    refused = _sealed_over_mcp(served, ada, analysis)

    assert refused.get("error", {}).get("code") == "not_found", refused
    assert log.list_baselines() == []


def test_an_analysis_the_caller_sees_is_sealed(served: ServedAccounts, archive: tuple[Any, Any]) -> None:
    store, log = archive
    analysis = _analyses(store)["here"]
    ada = cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

    over_rest = _sealed_over_rest(served, analysis)
    over_mcp = _sealed_over_mcp(served, ada, analysis)

    assert over_rest.status_code == 200, over_rest.text
    assert "baseline_id" in over_mcp, over_mcp
    assert [baseline["analysis_id"] for baseline in log.list_baselines()] == [analysis, analysis]
