"""Every read that is answered whole either cannot outgrow its budget, or is named here as one that can.

A read over its budget is refused, and the refusal names the arguments that make the answer smaller
(`response_contract.NARROWING_ARGUMENTS`: `limit`, `fields`, `detail`, `section`, …). A read that
takes none of them is refused with `narrow_by: []`, and its caller is left with nothing to do: the
arrangement of a 37-element diagram, the test set of a stress analysis and a candidate of ninety
operations could each be read by no call at all. Each was classed `item`, and the class was right
until the record grew.

A page continues by its cursor, an export is a file, and an item budgeted per requested item is sized
by its caller, who holds the remedy. Every other read tool takes a narrowing argument or stands in
one of two registers:

* `DOES_NOT_GROW_WITH_CONTENT` — what bounds the answer, in a sentence a reviewer can weigh. A new
  read is added here by whoever can say so.
* `ANSWERED_WHOLE` — reads of one record that hold a list growing with what the record holds, and
  cannot be narrowed. A debt, and **shrink-only**: an entry leaves when its read pages or takes a
  narrowing argument, and the ceiling is lowered with it. A new read does not join; it pages.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.application.response_contract import NARROWING_ARGUMENTS
from src.infrastructure.mcp.read_tool_responses import READ_TOOL_RESPONSES

DOES_NOT_GROW_WITH_CONTENT: Mapping[str, str] = {
    "artifact_query_stats": "counts by type, domain and status: as many rows as the ontology has of those",
    "artifact_query_caller_access": "the caller's own roles and spaces, a handful of names",
    "artifact_query_sync_status": "one status record of the repository's synchronisation",
    "artifact_help": "the catalogue of types the ontology declares, not of what a model holds",
    "analysis_perspectives": "the catalogue of perspectives the deployment declares",
    "assurance_store_status": "one status record of the confidential store",
    "assurance_stats": "counts by node and edge type: as many rows as the assurance ontology has types",
    "assurance_security_stats": "counts by severity and state, a fixed set of each",
    "assurance_guidance": "the method guidance for one topic, shipped text",
    "assurance_scan_ai_candidates": "one verdict for each entity the call names: sized by its own arguments",
    "assurance_reconcile_aibom": "one row for each component the call submits: sized by its own arguments",
    "assurance_model_this": "one suggestion for the one node the call names",
    "assurance_promotion_preflight": "one verdict for each node the call names: sized by its own arguments",
}

ANSWERED_WHOLE: Mapping[str, str] = {
    "artifact_query_document_tables": "every row of every typed table of one document",
    "artifact_query_find_neighbors": "every neighbour of a hub within max_hops; a refusal does not name conn_type",
    "artifact_query_witness_chain": "not examined: the chain between two entities, answered whole",
    "artifact_aibom_coverage": "not examined: coverage over every AI component of the repository",
    "artifact_read_review": "every change of one review",
    "scratchpad_read": "every note and link of one scratchpad",
    "candidate_compare": "the composed view, every difference and every standing of one candidate",
    "candidate_check": "every overlap and conflict among the candidates named",
    "analysis_progress": "every stressor, end state and adaptation of one stress analysis, by state",
    "analysis_incidence": "every stressor of one stress analysis with the components it lands on",
    "analysis_residuality": "every analysis that judged one candidate, each with its stressors",
    "assurance_read_node": "one node with every edge and reference it holds; its override states the measured size",
    "assurance_vulnerability_impact": "not examined: every component one vulnerability reaches",
    "assurance_security_metrics": "not examined: the metrics around one anchor entity",
}

#: Lowered when an entry leaves `ANSWERED_WHOLE`; never raised.
ANSWERED_WHOLE_CEILING = 14


def _registered_tools() -> dict[str, Any]:
    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write  # noqa: PLC0415
    from src.infrastructure.mcp.mcp_assurance_server import (  # noqa: PLC0415
        mcp_assurance_read,
        mcp_assurance_write,
    )

    return {
        tool.name: tool
        for server in (mcp_read, mcp_write, mcp_assurance_read, mcp_assurance_write)
        for tool in server._tool_manager.list_tools()  # noqa: SLF001
    }


def _takes_no_narrowing_argument(tool: Any) -> bool:
    return not set(NARROWING_ARGUMENTS) & set((tool.parameters or {}).get("properties") or {})


def _answered_whole() -> set[str]:
    """Reads a refusal has no cursor, file or request size to point at: an item or a catalog as declared."""
    return {
        name for name, contract in READ_TOOL_RESPONSES.items()
        if contract.response_class in {"item", "catalog"} and contract.per_requested_item is None
    }


def _without_a_remedy() -> set[str]:
    """Of those, the registered tools that take no narrowing argument. A mount this process does not
    register (the assurance tools without their store) is not judged, and its entries stand."""
    tools = _registered_tools()
    return {name for name in _answered_whole() if name in tools and _takes_no_narrowing_argument(tools[name])}


def test_every_read_answered_whole_is_bounded_or_named_as_a_debt() -> None:
    unaccounted = _without_a_remedy() - set(DOES_NOT_GROW_WITH_CONTENT) - set(ANSWERED_WHOLE)

    assert sorted(unaccounted) == [], (
        "a read that takes no narrowing argument is refused with `narrow_by: []` once its answer outgrows the "
        f"budget; page it (domain.paging), or say in DOES_NOT_GROW_WITH_CONTENT what bounds it: {sorted(unaccounted)}"
    )


def test_a_read_stands_in_one_register_and_only_while_it_has_no_remedy() -> None:
    both = set(DOES_NOT_GROW_WITH_CONTENT) & set(ANSWERED_WHOLE)
    tools = _registered_tools()
    entered = set(DOES_NOT_GROW_WITH_CONTENT) | set(ANSWERED_WHOLE)
    stale = (entered - _answered_whole()) | {
        name for name in entered if name in tools and not _takes_no_narrowing_argument(tools[name])
    }

    assert (sorted(both), sorted(stale)) == ([], []), (
        f"in both registers: {sorted(both)}; paged, narrowed or gone, so remove from the register: {sorted(stale)}"
    )


def test_the_debt_only_shrinks_and_every_entry_says_what_it_holds() -> None:
    assert len(ANSWERED_WHOLE) <= ANSWERED_WHOLE_CEILING, "a new read pages; it does not join the debt"
    reasons = {**DOES_NOT_GROW_WITH_CONTENT, **ANSWERED_WHOLE}
    assert [name for name, reason in reasons.items() if len(reason.strip()) < 20] == []
