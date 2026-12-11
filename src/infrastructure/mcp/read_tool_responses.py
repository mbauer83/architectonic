"""Every MCP read tool's response class: the MCP half of the response contract.

The REST half is a column on the route-policy row; MCP has no per-tool row for reads beyond the
safety presets, so this table is it. `OperationServer` refuses to register a read-only tool that has
no row here, on any of the four mounts, so a new read arrives with its class or not at all. A tool
that writes answers its receipt, an `item`, and needs no row.

A `page` row may name its own default page size where the house default would not fit the budget —
`assurance_fmea_matrix`, whose summary row is around a kilobyte of YAML and as much again of
structured content, both of which the budget counts.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from src.application.artifacts.keyword_search import SEARCH_PAGE_SIZE
from src.application.response_contract import (
    CATALOG,
    EXPORT,
    ITEM,
    PAGE,
    BudgetOverride,
    PerRequestedItem,
    ResponseContract,
)
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, effective_limit
from src.infrastructure.write.operation_registry import operation_registry

#: How every page-class tool's description says it is continued, in one sentence.
PAGE_HINT = (
    f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); total counts the whole "
    "collection, and next_cursor, when not null, is passed back as cursor for the next page. "
)

#: How every page-class tool's description says its rows are narrowed, in one sentence. Projection is
#: an MCP argument only: it trims what an agent reads, and a REST row is a typed contract whose
#: OpenAPI schema a projected row would contradict.
FIELDS_HINT = (
    "fields: optional list of the keys each row keeps, in that order; a key a row does not carry is "
    "left out, and the page's own keys (next_cursor, total) are always kept. "
)

#: The FMEA summary page that fits 32 KB over both halves of a tool result. A summary row of the grown
#: fixture costs about 2.1 KB as the transport frames it (the YAML text, escaped, beside the structured
#: content), so 25 rows were 52 KB; 15 rows leave room for longer names than the fixture's.
FMEA_MATRIX_PAGE_SIZE = 15

#: The verification page that fits 32 KB over both halves of a tool result. A finding about the
#: architecture graph names its subject and the relationships it rests on, 0.7 to 1.1 KB as the
#: transport frames it, so the house page of fifty was 35 KB on a store with that many findings and
#: the call made with no arguments was refused. The counts and the verdict are of every finding
#: whatever the page holds, and `limit` asks for more of them at once.
VERIFICATION_PAGE_SIZE = 25

#: The page of `artifact_verify`, whose row is one finding about one file. A finding names the ids it
#: is about, so its sentence is its own and the page states each in full beside the row that names it:
#: 0.7 to 1.3 KB a finding as the transport frames it, measured on a diagram recording entities it does
#: not draw. Fifteen leave room for longer ids and paths than that fixture's; `limit` asks for more.
ARTIFACT_VERIFICATION_PAGE_SIZE = 15

#: The page of `artifact_query_diagram_layout`, whose row is one drawn element, box or relation beside
#: its stored layout entry. A relation with a stored route is the largest: its key names both ends, and
#: the route its sides and bends, about 0.9 KB as the transport frames it. Twenty-five leave room for
#: longer labels and routes than the measured diagram's; `limit` asks for more.
DIAGRAM_LAYOUT_PAGE_SIZE = 25

#: The page of `analysis_test_set`, whose row is one test stressor with every verdict on it. A stressor
#: is a sentence and each verdict's reasoning another, so a row judged on two architectures is about
#: 1.8 KB as the transport frames it (measured on thirty stressors judged on the naive and one adapted
#: architecture). Ten leave room for a third architecture and longer reasoning; `limit` asks for more.
TEST_SET_PAGE_SIZE = 10

#: The page of `candidate_read` and of `candidate_standing`, whose row is one recorded operation. A create
#: carries its element's fields and a standing the value the model holds, so a row is several hundred
#: bytes in each half of the answer and the house default of 50 leaves no room for long descriptions.
CANDIDATE_OPERATIONS_PAGE_SIZE = 25

#: A failure mode's read states its factors and the occurrence evidence about its element. The evidence
#: is the part that grows with the element's neighbourhood, and every read states it a page of facts at
#: a time (`fmea_occurrence_evidence.FACTS_PER_PAGE` where none is asked for), so the answer grows to
#: one page and no further; `assurance_fmea_factors` continues it by cursor.
FAILURE_MODE_READ = ITEM.sized_by_what("sized by one page of a failure mode's occurrence evidence")

#: Authoring guidance asked about nothing answers the type index, a few kilobytes. Asked about a
#: domain or several types, it answers each type's creation guidance, its composed context and the
#: connection-type guidance, which is ontology-sized rather than model-sized: the largest shipped
#: domain (`common`, eleven types) is about 53 KB as sent. A narrower filter answers less.
AUTHORING_GUIDANCE = ResponseContract("catalog", BudgetOverride(
    64 * 1024,
    "a filter naming a domain or several types answers each one's guidance; the largest shipped domain is ~53 KB",
))

#: The viewpoint tool lists and reads a catalog, and executes a query whose answer is bounded by
#: configured limits it states with `truncated`; a refusal names the settings to lower.
#: Measured over the shipped library on this repository's own model at the MCP defaults (10 entities,
#: 20 connections): every execution within 24 KB as sent but `motivation-coverage`, whose trace table
#: — the answer a traceability viewpoint exists for — is ~66 KB.
VIEWPOINT_QUERY = ResponseContract("catalog", BudgetOverride(
    96 * 1024,
    "a trace-pattern execution's trace table at the MCP defaults (10 entities, 20 connections) is ~66 KB "
    "as sent (motivation-coverage); every other shipped viewpoint executes within 24 KB",
), remedy=(
    "An execution is bounded by its limit and connection_limit, which default to the settings "
    "viewpoints.execution_default_entity_limit_mcp and viewpoints.execution_default_connection_limit_mcp; "
    "pass smaller ones, or lower those settings."
))

def _entities_named(entity_ids: object) -> int:
    return len(entity_ids) if isinstance(entity_ids, list) else 0


#: A scaffold declares each entity it is asked for, a row describing it, and every connection among them
#: twice (as an arrow and as a row). The widest diagram of the self-model, 37 entities, answers ~34 KB as
#: sent, under 1 KB an entity; a densely connected selection takes more, which the 2 KB allows.
DIAGRAM_SCAFFOLD = ITEM.sized_by_the_request(PerRequestedItem(
    2 * 1024,
    "a scaffold states each entity named in entity_ids and the connections among them: ~1 KB an entity as sent",
    lambda arguments: _entities_named(arguments.get("entity_ids")),
))

#: An operation's record states every item of the batch it ran as it was applied. A dry run deleting each
#: diagram of the self-model, 61 items, answers ~38 KB as sent, about 0.6 KB an item; an item that was
#: refused carries its reason, which the 2 KB allows.
OPERATION_RECORD = ITEM.sized_by_the_request(PerRequestedItem(
    2 * 1024,
    "an operation's record states each item of the batch its caller submitted: ~0.6 KB an item as sent",
    lambda arguments: operation_registry.item_count(str(arguments.get("operation_id") or "")),
))

READ_TOOL_RESPONSES: Mapping[str, ResponseContract] = MappingProxyType({
    # ── architecture repository ─────────────────────────────────────────────
    "artifact_query_stats": CATALOG,
    "artifact_query_caller_access": ITEM,
    "artifact_query_sync_status": CATALOG,
    "artifact_query_list_artifacts": PAGE,
    "artifact_query_read_artifact": ITEM,
    "artifact_query_document_tables": ITEM,
    "artifact_query_search_artifacts": PAGE.with_page_size(SEARCH_PAGE_SIZE),
    "artifact_query_find_connections_for": PAGE,
    "artifact_query_find_neighbors": ITEM,
    "artifact_diagram_scaffold": DIAGRAM_SCAFFOLD,
    "artifact_query_datatype_types": PAGE,
    "artifact_query_viewpoint": VIEWPOINT_QUERY,
    "artifact_query_witness_chain": ITEM,
    "artifact_query_icons": PAGE,
    "artifact_query_diagram_layout": PAGE.with_page_size(DIAGRAM_LAYOUT_PAGE_SIZE),
    "artifact_aibom_export": EXPORT,
    "artifact_aibom_coverage": CATALOG,
    "artifact_verify": PAGE.with_page_size(ARTIFACT_VERIFICATION_PAGE_SIZE),
    "artifact_list_changes": PAGE,
    "artifact_list_reviews": PAGE,
    "artifact_read_review": ITEM,
    "artifact_list_change_notices": PAGE,
    "artifact_help": CATALOG,
    "artifact_authoring_guidance": AUTHORING_GUIDANCE,
    "artifact_get_operation": OPERATION_RECORD,
    "scratchpad_list": PAGE,
    "scratchpad_read": ITEM,
    "candidate_list": PAGE,
    "candidate_read": PAGE.with_page_size(CANDIDATE_OPERATIONS_PAGE_SIZE),
    "candidate_standing": PAGE.with_page_size(CANDIDATE_OPERATIONS_PAGE_SIZE),
    "candidate_compare": ITEM,
    "candidate_check": ITEM,
    "analysis_progress": ITEM,
    "analysis_incidence": ITEM,
    "analysis_test_set": PAGE.with_page_size(TEST_SET_PAGE_SIZE),
    "analysis_residuality": ITEM,
    "analysis_perspectives": CATALOG,
    # ── assurance ───────────────────────────────────────────────────────────
    "assurance_store_status": CATALOG,
    "assurance_stats": CATALOG,
    "assurance_security_stats": CATALOG,
    "assurance_guidance": CATALOG,
    "assurance_list_analyses": PAGE,
    "assurance_list_nodes": PAGE,
    "assurance_read_node": FAILURE_MODE_READ,
    "assurance_list_edges": PAGE,
    "assurance_verify": PAGE.with_page_size(VERIFICATION_PAGE_SIZE),
    "assurance_risk_register": PAGE,
    "assurance_coverage": PAGE,
    "assurance_case_completeness": PAGE,
    "assurance_stpa_complete": PAGE,
    "assurance_cast_complete": PAGE,
    "assurance_grc_complete": PAGE,
    "assurance_draft_gsn": PAGE,
    "assurance_fmea_matrix": PAGE.with_page_size(FMEA_MATRIX_PAGE_SIZE),
    "assurance_fmea_factors": FAILURE_MODE_READ,
    "assurance_list_bom_components": PAGE,
    "assurance_list_vulnerabilities": PAGE,
    "assurance_vulnerability_impact": ITEM,
    "assurance_security_metrics": ITEM,
    "assurance_scan_ai_candidates": ITEM,
    "assurance_aibom_export": EXPORT,
    "assurance_reconcile_aibom": ITEM,
    "assurance_model_this": ITEM,
    "assurance_promotion_preflight": ITEM,
})


def read_tool_response(tool_name: str) -> ResponseContract:
    """A read tool's contract, or `LookupError` naming where to declare it — never a silent default."""
    contract = READ_TOOL_RESPONSES.get(tool_name)
    if contract is None:
        raise LookupError(
            f"No response class for the read tool {tool_name!r} — declare it in "
            "src/infrastructure/mcp/read_tool_responses.py (item, page, catalog or export)."
        )
    return contract


def is_read_tool(tool_name: str) -> bool:
    """Whether a tool is a read, whose answer may be refused over its budget — not a write's receipt."""
    return tool_name in READ_TOOL_RESPONSES


def tool_response(tool_name: str) -> ResponseContract:
    """What any tool's answer may be: a read's declared contract, and a write's receipt."""
    return READ_TOOL_RESPONSES.get(tool_name, ITEM)


def page_size(tool_name: str, requested: int | None) -> int:
    """The page a read tool serves: what the caller asked for, or its row's default, clamped."""
    default = read_tool_response(tool_name).default_page_size
    return effective_limit(requested if requested is not None else default)
