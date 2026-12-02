"""The method checks, the argument pass and the GSN draft name only what their reader may see.

`assurance_stpa_complete`, `assurance_cast_complete`, `assurance_grc_complete`, `assurance_case_completeness`
and `assurance_draft_gsn` read the raw store: without `analysis_id` they reported over every engagement and
every level, and their gap lists carried the ids and names of the nodes they found. The REST completeness
route checked that its analysis was visible and then reported over all of the analysis' nodes, including
those above the reader's clearance. Each now reads the graph the exposure policy admits.

The reader here is cleared to TLP:AMBER and reads engagement X; the store holds, in X, AMBER work and a
RED node in each analysis, and in Y the same AMBER work. Every answer is searched as text for any id or name
of Y's, or of a RED node: a check that leaked would name one in a gap, a claim or a count's neighbour.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.context import ServerRequestContext
from mcp_types import CallToolRequestParams
from starlette.requests import Request

from src.application.access.default_policies import READER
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
METHODS = ("STPA", "GRC", "CAST")

#: What each method's check finds wanting in a node made alone: every one is a gap, so each is named.
_GAPPED = {"STPA": "hazard", "GRC": "risk", "CAST": "incident"}


@dataclass
class Content:
    """The ids made, by whether this reader may see them; and every name made, likewise."""

    analyses: dict[tuple[str, str], str] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)
    unseen: set[str] = field(default_factory=set)


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    from src.infrastructure.assurance._archive import SQLCipherAssuranceArchive
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        archive = SQLCipherAssuranceArchive(opened._thread_conn_or_none)  # noqa: SLF001
        bundle = SimpleNamespace(
            store=opened, archive=archive, snapshot_store=None, vex_store=None,
            store_backend="sqlcipher", signals_backend="sqlcipher", archive_backend="standard",
        )
        monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: bundle)
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> Iterator[ServedAccounts]:
    for name in (ENGAGEMENT, OTHER):
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS,
        served=lambda: [(ENGAGEMENT, None), (OTHER, None)],
    )
    _served.serve_none()


@pytest.fixture()
def content(store: Any) -> Content:
    """In each engagement and method, an AMBER analysis holding an AMBER node and a RED one, each a gap;
    beside them, an AMBER loss and constraint, so the argument pass and the draft have something to name."""
    made = Content()
    for engagement in (ENGAGEMENT, OTHER):
        for method in METHODS:
            analysis = store.create_analysis(f"{method} of {engagement}", method, tlp=TLP_AMBER, engagement=engagement)
            made.analyses[(engagement, method)] = analysis
            for tlp in (TLP_AMBER, TLP_RED):
                for node_type in (_GAPPED[method], "loss", "assurance-constraint"):
                    name = f"{node_type} {tlp} {method} {engagement}"
                    node = str(store.create_node(node_type, name, tlp=tlp, analysis_id=analysis, engagement=engagement))
                    shown = engagement == ENGAGEMENT and tlp == TLP_AMBER
                    (made.seen if shown else made.unseen).update({node, name})
    return made


@pytest.fixture()
def reader(served: ServedAccounts) -> Any:
    """Cleared to TLP:AMBER, reading engagement X only."""
    return cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)


def _over_mcp(served: ServedAccounts, holder: Any, tool: str, arguments: dict[str, Any], *, write: bool = False) -> str:
    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": tool, "arguments": arguments}, request_id=1, request=request,
    )
    server = mcp_assurance_server.mcp_assurance_write if write else mcp_assurance_server.mcp_assurance_read
    entry = server._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=arguments))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    structured = wire.get("structuredContent")
    assert structured is not None and not wire.get("isError"), wire
    return json.dumps(structured)


def _over_rest(served: ServedAccounts, path: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, "bo").status_code == 200
    return browser.get(path)


def _named(answer: str, among: set[str]) -> set[str]:
    return {item for item in among if item in answer}


_CHECKS = (
    "assurance_stpa_complete", "assurance_grc_complete", "assurance_cast_complete",
    "assurance_case_completeness", "assurance_draft_gsn",
)


class TestOverMcp:
    @pytest.mark.parametrize("tool", _CHECKS)
    def test_across_the_store_a_check_names_only_what_the_reader_may_see(
        self, served: ServedAccounts, reader: Any, content: Content, tool: str,
    ) -> None:
        answer = _over_mcp(served, reader, tool, {"limit": 200})

        assert _named(answer, content.unseen) == set()
        assert _named(answer, content.seen), "the answer reports on what the reader may see"
        assert json.loads(answer)["visibility_limited"] is True

    @pytest.mark.parametrize("tool", _CHECKS)
    def test_of_one_analysis_a_check_names_none_of_its_red_nodes(
        self, served: ServedAccounts, reader: Any, content: Content, tool: str,
    ) -> None:
        method = {"assurance_grc_complete": "GRC", "assurance_cast_complete": "CAST"}.get(tool, "STPA")
        analysis = content.analyses[(ENGAGEMENT, method)]

        answer = _over_mcp(served, reader, tool, {"analysis_id": analysis, "limit": 200})

        assert _named(answer, content.unseen) == set()
        assert json.loads(answer)["visibility_limited"] is True, "a RED node of the analysis was withheld"

    def test_of_another_engagements_analysis_a_check_names_nothing_of_it(
        self, served: ServedAccounts, reader: Any, content: Content,
    ) -> None:
        answer = _over_mcp(
            served, reader, "assurance_stpa_complete", {"analysis_id": content.analyses[(OTHER, "STPA")]},
        )

        assert _named(answer, content.unseen) == set()

    def test_a_node_read_names_no_edge_to_a_node_the_reader_may_not_see(
        self, served: ServedAccounts, reader: Any, content: Content, store: Any,
    ) -> None:
        analysis = content.analyses[(ENGAGEMENT, "STPA")]
        hazards = {
            node["tlp"]: str(node["node_id"]) for node in store.list_nodes(analysis_id=analysis)
            if node["node_type"] == "hazard"
        }
        amber, red = hazards[TLP_AMBER], hazards[TLP_RED]
        store.add_edge(amber, red, "leads-to")

        answer = _over_mcp(served, reader, "assurance_read_node", {"node_id": amber})

        assert json.loads(answer)["node"]["node_id"] == amber
        assert red not in answer and _named(answer, content.unseen) == set()

    def test_the_promotion_preflight_names_only_what_the_reader_may_see(
        self, served: ServedAccounts, reader: Any, content: Content,
    ) -> None:
        answer = _over_mcp(served, reader, "assurance_promotion_preflight", {}, write=True)

        assert _named(answer, content.unseen) == set()
        assert _named(answer, content.seen), "the preflight warns about the reader's AMBER constraints"


class TestOverRest:
    @pytest.mark.parametrize("method", METHODS)
    def test_an_analysis_completeness_names_none_of_its_red_nodes(
        self, served: ServedAccounts, reader: Any, content: Content, method: str,
    ) -> None:
        answer = _over_rest(served, f"/api/assurance/analyses/{content.analyses[(ENGAGEMENT, method)]}/completeness")

        assert answer.status_code == 200, answer.text
        assert _named(answer.text, content.unseen) == set()
        assert _named(answer.text, content.seen), "the report names the reader's own gaps"
        assert answer.json()["visibility_limited"] is True

    @pytest.mark.parametrize("method", METHODS)
    def test_another_engagements_analysis_is_not_found(
        self, served: ServedAccounts, reader: Any, content: Content, method: str,
    ) -> None:
        answer = _over_rest(served, f"/api/assurance/analyses/{content.analyses[(OTHER, method)]}/completeness")

        assert answer.status_code == 404

    def test_the_gsn_draft_names_none_of_its_red_nodes(
        self, served: ServedAccounts, reader: Any, content: Content,
    ) -> None:
        answer = _over_rest(served, f"/api/assurance/analyses/{content.analyses[(ENGAGEMENT, 'STPA')]}/gsn/draft")

        assert answer.status_code == 200, answer.text
        assert _named(answer.text, content.unseen) == set()

    def test_the_baselines_listed_are_those_of_analyses_the_reader_may_see(
        self, served: ServedAccounts, reader: Any, content: Content, store: Any,
    ) -> None:
        from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context

        archive = get_assurance_context().archive
        archive.append("CREATE", payload={"test": "setup"})
        mine = archive.seal_baseline(notes="X baseline", analysis_id=content.analyses[(ENGAGEMENT, "CAST")])
        archive.seal_baseline(notes="Y baseline", analysis_id=content.analyses[(OTHER, "CAST")])
        archive.seal_baseline(notes="whole-store baseline")

        answer = _over_rest(served, "/api/assurance/baselines")

        assert answer.status_code == 200, answer.text
        assert [item["baseline_id"] for item in answer.json()["items"]] == [mine["baseline_id"]]
