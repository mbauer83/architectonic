"""A failure mode on a hub can be read whole, a page of its evidence at a time, on every surface.

The occurrence evidence states one fact per stand-in pair that shares a provider, so on an element
with many siblings it runs to hundreds of lines. Stated whole, the answer was refused as over its
budget; stated as the first ten facts of each kind with a count of the rest, it fitted, and the rest
could only be had with `detail='full'`, which on such an element was refused again — for exactly the
elements most worth judging.

Every read now states the evidence a page of facts at a time: its total, and a cursor the factor read
continues from, over MCP and over REST alike. No argument makes one answer the whole of it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_occurrence_evidence import FACTS_PER_PAGE
from src.application.response_contract import CLASS_BUDGETS
from src.application.response_shaping import omit_nulls
from src.domain.assurance.fmea_structural_signals import TypedEdge
from src.infrastructure.mcp.mcp_assurance_server import mcp_assurance_read
from tests.support.api_app import build_api_app
from tests.support.mcp_client_session import answer_as_a_client

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HUB = "APP@1800000001.hubhub"
DEPENDENT = "APP@1800000002.depend"
PROVIDER = "APP@1800000003.provid"
SIBLINGS = 400
FACTORS = ("severity", "occurrence", "detectability")


def _serving(number: int, source: str, target: str) -> TypedEdge:
    return TypedEdge(f"edge-{number}", source, target, "archimate-serving", "dependency", 4)


def _hub_basis() -> ArchitectureBasis:
    """One dependent served by the hub and by every sibling, all of them relying on one provider."""
    stand_ins = [HUB, *(f"APP@18000001{n:02d}.sibling" for n in range(SIBLINGS))]
    edges = [
        edge
        for number, stand_in in enumerate(stand_ins)
        for edge in (
            _serving(2 * number, DEPENDENT, stand_in),
            _serving(2 * number + 1, stand_in, PROVIDER),
        )
    ]
    return ArchitectureBasis(edges=tuple(edges), assembled=True)


@pytest.fixture()
def failure_mode_on_a_hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from src.infrastructure.assurance import architecture_basis
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore
    from src.infrastructure.mcp.assurance_mcp import fmea_read_tools
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from tests.support.assurance_store_template import provision_store

    db_path = tmp_path / "hub.db"
    provision_store(db_path)
    opened = SQLCipherAssuranceStore(db_path)
    opened.unlock()
    analysis = str(opened.create_analysis("Hub failure modes", "FMEA", tlp="TLP:WHITE"))
    controller = str(opened.create_node("control-structure-node", "Controller", analysis_id=analysis))
    opened.register_arch_ref(controller, HUB, "binds-to")
    node_id = str(opened.create_node(
        "failure-mode", "Hub stops", failure_type="no-function", analysis_id=analysis,
    ))
    opened.register_arch_ref(node_id, HUB, "binds-to")

    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: SimpleNamespace(store=opened))
    monkeypatch.setattr(fmea_read_tools, "current_architecture_basis", _hub_basis)
    monkeypatch.setattr(architecture_basis, "current_architecture_basis", _hub_basis)
    yield node_id
    opened.lock()


def _call(tool: str, **arguments: object) -> dict[str, Any]:
    return answer_as_a_client(mcp_assurance_read, tool, **arguments)


def _digests(report: dict[str, Any]) -> dict[str, str]:
    return {name: report["factors"][name]["basis_digest"] for name in FACTORS}


class _Context:
    def __init__(self, store: Any) -> None:
        self.store = store
        self.archive = None
        self.max_classification = "TLP:RED"

    def is_available(self) -> bool:
        return bool(self.store.is_unlocked())


def _over_rest(node_id: str, **query: object) -> dict[str, Any]:
    from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
    from src.infrastructure.rest.routers.assurance import _fmea_routes

    store = AssuranceContext._bundle(None).store  # type: ignore[arg-type]  # noqa: SLF001
    with (
        patch.object(_fmea_routes, "get_assurance_context", return_value=_Context(store)),
        patch.object(_fmea_routes, "current_architecture_basis", _hub_basis),
    ):
        client = TestClient(build_api_app(_fmea_routes.fmea_router), raise_server_exceptions=False)
        response = client.get(f"/api/assurance/nodes/{node_id}/factors", params=query)
    assert response.status_code == 200, response.text
    return dict(response.json())


def _over_mcp(node_id: str, **arguments: object) -> dict[str, Any]:
    answer = _call("assurance_fmea_factors", node_id=node_id, **arguments)
    assert "error" not in answer, answer.get("error")
    return answer


Read = Callable[..., dict[str, Any]]
SURFACES = pytest.mark.parametrize("read", [_over_mcp, _over_rest], ids=["mcp", "rest"])


def _every_page(read: Read, node_id: str, **arguments: object) -> list[dict[str, Any]]:
    pages = [read(node_id, **arguments)]
    while (cursor := pages[-1]["occurrence_evidence"].get("next_cursor")) is not None:
        assert len(pages) <= SIBLINGS, "the cursor never ends"
        pages.append(read(node_id, cursor=cursor, **arguments))
    return pages


def _facts(page: dict[str, Any]) -> list[str]:
    return str(page["occurrence_evidence"]["fact_lines"]).split("\n")


def test_the_fixture_is_a_hub_whose_whole_evidence_is_over_the_budget(failure_mode_on_a_hub: str) -> None:
    """Otherwise the tests below would pass against a read that bounds nothing."""
    pages = _every_page(_over_rest, failure_mode_on_a_hub, limit=200)
    whole = "\n".join(fact for page in pages for fact in _facts(page))

    assert 2 * len(whole.encode()) > (CLASS_BUDGETS["item"].mcp or 0)


@SURFACES
def test_a_read_states_the_first_page_and_how_many_facts_there_are(read: Read, failure_mode_on_a_hub: str) -> None:
    evidence = read(failure_mode_on_a_hub)["occurrence_evidence"]

    assert len(evidence["fact_lines"].split("\n")) == FACTS_PER_PAGE
    assert evidence["total"] > SIBLINGS
    assert evidence["next_cursor"]
    assert "capped_kinds" not in evidence


@SURFACES
def test_following_the_cursor_states_every_fact_once(read: Read, failure_mode_on_a_hub: str) -> None:
    pages = _every_page(read, failure_mode_on_a_hub, limit=100)

    stated = [fact for page in pages for fact in _facts(page)]
    assert len(stated) == len(set(stated)) == pages[0]["occurrence_evidence"]["total"]
    assert sum("stand in for each other" in fact for fact in stated) == SIBLINGS


@SURFACES
def test_every_page_carries_the_same_factors_and_digests(read: Read, failure_mode_on_a_hub: str) -> None:
    """The factors, the digests and the rows an occurrence judgement cites are whole on every page."""
    first, *later = _every_page(read, failure_mode_on_a_hub, limit=100)

    assert all(digest for factor, digest in _digests(first).items() if factor != "occurrence")
    assert first["occurrence_evidence"]["rows"]
    assert all(page["occurrence_evidence"]["rows"] == first["occurrence_evidence"]["rows"] for page in later)
    assert all(_digests(page) == _digests(first) for page in later)


def test_both_surfaces_state_the_same_pages(failure_mode_on_a_hub: str) -> None:
    """But for the nulls a tool result leaves out: the last page's cursor, a factor nobody asserted."""
    over_rest = omit_nulls(_every_page(_over_rest, failure_mode_on_a_hub))

    assert _every_page(_over_mcp, failure_mode_on_a_hub) == over_rest


@pytest.mark.parametrize("detail", ["summary", "full"])
def test_a_call_that_still_passes_detail_is_refused(detail: str, failure_mode_on_a_hub: str) -> None:
    """`detail` once chose between a summary and every fact; paging replaced it, and it was accepted without
    effect for one release. Removed in 0.14.0: a call passing it is refused rather than answered."""
    from mcp.types import TextContent

    from tests.support.mcp_client_session import call_as_a_client

    result = call_as_a_client(
        mcp_assurance_read, "assurance_fmea_factors", node_id=failure_mode_on_a_hub, detail=detail,
    )

    assert result.is_error, result.structured_content
    assert "'detail'" in next(block.text for block in result.content if isinstance(block, TextContent))


def test_reading_the_node_answers_the_first_page_of_the_same_report(failure_mode_on_a_hub: str) -> None:
    answer = _call("assurance_read_node", node_id=failure_mode_on_a_hub)

    assert "error" not in answer, answer.get("error")
    assert answer["factor_report"] == _over_mcp(failure_mode_on_a_hub)
