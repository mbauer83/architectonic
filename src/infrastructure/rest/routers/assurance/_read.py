"""Unlock-gated HTTP read endpoints for the confidential assurance store.

All endpoints share one pattern:
  1. Build an AssuranceExposurePolicy and check whether the store is locked.
  2. Fetch from the store/archive/connector and apply the policy.
  3. Return with Cache-Control: no-store.

Response semantics (per the AssuranceExposurePolicy contract):
  - Locked store           → 423 Locked
  - Collection reads       → omit above-ceiling records; visibility_limited flag
  - Direct read (/nodes/:id) → 404 for absent AND above-ceiling (indistinguishable)
  - HTTP 403               → never on reads (would disclose existence)
  - All responses          → Cache-Control: no-store
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from src.application.assurance.edge_enrichment import enrich_edges, visible_nodes_by_id
from src.application.assurance.element_identity import nodes_referencing
from src.application.assurance.exposed_graph import exposed_baselines, exposed_graph
from src.application.assurance.exposure import AssuranceExposurePolicy, Visible, exposure_policy_of
from src.application.assurance.fmea_lens import failure_mode_summary
from src.application.assurance.node_degrees import with_degrees
from src.application.assurance.node_listing import (
    EdgeFilter,
    NodeFilter,
    list_visible_edges,
    list_visible_nodes,
    node_row,
)
from src.application.assurance.node_sorting import MOST_RECENTLY_UPDATED_FIRST
from src.application.assurance.provenance import analyses_by_id, author_of, provenance
from src.application.assurance.queries import coverage_page, risk_register_page
from src.application.response_shaping import page_body, records_page
from src.domain.paging import PageRequest, page_of_ranking, ranking_depth
from src.infrastructure.assurance.architecture_basis import current_architecture_basis
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext, get_assurance_context
from src.infrastructure.rest.contracts.assurance_nodes import (
    AssuranceEdgeListResponse,
    AssuranceEdgesAmongRequest,
    AssuranceNodeDetailResponse,
    AssuranceNodeListResponse,
)
from src.infrastructure.rest.contracts.assurance_queries import (
    AssuranceBaselineListResponse,
    AssuranceCoverageResponse,
    AssuranceRiskRegisterResponse,
    AssuranceSearchResponse,
    AssuranceStatsResponse,
)
from src.infrastructure.rest.contracts.assurance_signals import ArchLensResponse
from src.infrastructure.rest.contracts.assurance_verification import AssuranceVerifyResponse
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_NODES
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.assurance._http import locked_response as _locked_response
from src.infrastructure.rest.routers.assurance._http import not_found_response as _not_found_response
from src.infrastructure.rest.routers.assurance._http import ok as _ok

logger = logging.getLogger(__name__)

read_router = APIRouter(tags=[TAG_ASSURANCE_NODES])

_NO_STORE = "no-store"


def _policy() -> tuple[AssuranceContext, AssuranceExposurePolicy]:
    # Defined locally (not imported) so the context lookup is patched at this module.
    ctx = get_assurance_context()
    return ctx, exposure_policy_of(ctx)


# ── Search ────────────────────────────────────────────────────────────────────

def _assurance_hit(
    node: dict[str, object],
    analyses_by_id: dict[str, dict[str, object]],
) -> dict[str, object]:
    """Shape a visible assurance node into the standard SearchHit envelope.

    Content snippets are intentionally excluded — they may contain classified text.

    The authoring analysis travels with the hit, because the surface that consumes this searches
    across the whole store on purpose: an FMEA's edge picker has to reach the hazard an STPA
    identified, and a candidate list of bare names gives the author no way to tell whose work they
    are reaching for. `author_of` resolves it against the analyses this reader may see, so a node
    whose analysis is above the ceiling reports none rather than naming it.
    """
    return {
        "record_type": "assurance-node",
        "artifact_id": str(node["node_id"]),
        "name": str(node.get("name", "")),
        "artifact_type": str(node.get("node_type", "")),
        "status": str(node.get("status", "")),
        "analysis": author_of(node, analyses_by_id),
    }


@read_router.get("/api/assurance/search", response_model=AssuranceSearchResponse)
def search_assurance_nodes(q: str, page: PageQuery) -> JSONResponse:
    """One page of the nodes this reader may see that match `q`, in rank order.

    A ranking has no key of its own, so the page is cut by rank (`page_of_ranking`), and the store is
    asked for twice the depth the page needs, because exposure filtering may drop some of what it
    ranks. ``total`` is how many visible hits were ranked, not how many match.
    """
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    depth = ranking_depth(page.limit, page.cursor)
    visible, _ = pol.filter_nodes(ctx.store.search_nodes(q.strip(), limit=depth * 2)) if q.strip() else ([], 0)
    cut = page_of_ranking(visible[:depth], limit=page.limit, cursor=page.cursor)
    visible_analyses, _ = pol.filter_analyses(ctx.store.list_analyses())
    by_id = analyses_by_id(visible_analyses)
    hits = [_assurance_hit(n, by_id) for n in cut.items]
    logger.info("assurance_search: ceiling=%s hits=%d (redacted telemetry)", pol.scope().ceiling, len(hits))
    return _ok({"query": q, **page_body(cut), "items": hits}, AssuranceSearchResponse)


# ── Nodes ─────────────────────────────────────────────────────────────────────

@read_router.get("/api/assurance/nodes", response_model=AssuranceNodeListResponse)
def list_assurance_nodes(
    page: PageQuery,
    node_type: str | None = None,
    status: str | None = None,
    concern_class: str | None = None,
    tlp: str | None = None,
    binding_status: str | None = None,
    analysis_id: str | None = None,
    unassigned: bool = False,
    arch_artifact_id: str | None = None,
    sort: str = MOST_RECENTLY_UPDATED_FIRST[0],
    order: str = MOST_RECENTLY_UPDATED_FIRST[1],
) -> JSONResponse:
    """One page of the assurance nodes this reader may see, filtered, in the requested order. `unassigned`
    keeps only those that record no engagement, which `POST /api/assurance/assign-engagement` gives to one.
    `arch_artifact_id` keeps only those that hold a reference to that architecture artifact."""
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    listing = list_visible_nodes(
        ctx.store, pol,
        NodeFilter(
            node_type=node_type, status=status, concern_class=concern_class, tlp=tlp,
            binding_status=binding_status or None, analysis_id=analysis_id, unassigned=unassigned,
            arch_artifact_id=arch_artifact_id or None,
        ),
        sort=sort, order=order, page=page, read_identity=lambda: current_architecture_basis().identity,
    )
    scope = pol.scope()
    # Degrees over the policy-filtered edge set, never the raw one: a count taken before the
    # filter would publish the existence of above-ceiling neighbours. See
    # `assurance_node_degrees`.
    visible_edges = exposed_graph(ctx.store, pol).edges
    return _ok({
        **page_body(listing.page),
        "items": with_degrees([node_row(node) for node in listing.page.items], visible_edges),
        "visibility_limited": scope.visibility_limited,
    }, AssuranceNodeListResponse)


@read_router.get("/api/assurance/nodes/{node_id}", response_model=AssuranceNodeDetailResponse)
def read_assurance_node(node_id: str) -> JSONResponse:
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    outcome = pol.apply_node(ctx.store.get_node(node_id))
    if not isinstance(outcome, Visible):
        raise _not_found_response()
    visible_nodes, _ = pol.filter_nodes(ctx.store.list_nodes())
    nodes_by_id = visible_nodes_by_id(visible_nodes)
    nodes_by_id[node_id] = outcome.value
    all_visible = frozenset(nodes_by_id)
    arch_refs = ctx.store.list_arch_refs(assurance_node_id=node_id)
    visible_analyses, _ = pol.filter_analyses(ctx.store.list_analyses())
    return _ok({
        "node": outcome.value,
        "outgoing_edges": enrich_edges(
            pol.filter_edges(ctx.store.list_edges(source_id=node_id), all_visible), nodes_by_id,
        ),
        "incoming_edges": enrich_edges(
            pol.filter_edges(ctx.store.list_edges(target_id=node_id), all_visible), nodes_by_id,
        ),
        "arch_refs": arch_refs,
        # Authorship and participation, resolved against the analyses this reader may see — a
        # borrowed entity has to look borrowed. See `assurance_provenance`.
        **provenance(
            outcome.value,
            participating_analysis_ids=ctx.store.list_participating_analyses(node_id),
            visible_analyses=visible_analyses,
        ),
        "visibility_limited": pol.scope().visibility_limited,
    }, AssuranceNodeDetailResponse)


# ── Edges ─────────────────────────────────────────────────────────────────────

@read_router.get("/api/assurance/edges", response_model=AssuranceEdgeListResponse)
def list_assurance_edges(
    page: PageQuery,
    source_id: str | None = None,
    target_id: str | None = None,
    conn_type: str | None = None,
) -> JSONResponse:
    """One page of the edges whose both ends this reader may see, by edge id, endpoints named."""
    return _edge_page(EdgeFilter(source_id=source_id, target_id=target_id, conn_type=conn_type), page)


@read_router.post("/api/assurance/edges/among", response_model=AssuranceEdgeListResponse)
def list_assurance_edges_among(body: AssuranceEdgesAmongRequest) -> JSONResponse:
    """List visible edges with both ends in the given node set, by edge id, endpoints named."""
    within = frozenset(node_id for identifier in body.node_ids if (node_id := identifier.strip()))
    return _edge_page(EdgeFilter(among=within), body.page_request())


def _edge_page(filters: EdgeFilter, page: PageRequest) -> JSONResponse:
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    listing = list_visible_edges(ctx.store, pol, filters, page=page)
    return _ok({
        **page_body(listing.page),
        "items": enrich_edges(list(listing.page.items), listing.visible_nodes),
        "visibility_limited": pol.scope().visibility_limited,
    }, AssuranceEdgeListResponse)


# ── Aggregates ────────────────────────────────────────────────────────────────

@read_router.get("/api/assurance/stats", response_model=AssuranceStatsResponse)
def assurance_stats() -> JSONResponse:
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    graph = exposed_graph(ctx.store, pol)
    return _ok(pol.redact_stats(graph.nodes, graph.edges), AssuranceStatsResponse)


@read_router.get("/api/assurance/coverage", response_model=AssuranceCoverageResponse)
def assurance_coverage(page: PageQuery) -> JSONResponse:
    """One page of the coverage gaps this reader may see, with every category's count."""
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    graph = exposed_graph(ctx.store, pol)
    return _ok(coverage_page(graph.nodes, graph.edges, page), AssuranceCoverageResponse)


@read_router.get("/api/assurance/verify", response_model=AssuranceVerifyResponse)
def assurance_verify(page: PageQuery) -> JSONResponse:
    """One page of the structural findings this reader may see, errors first, each message once, with the
    references of the visible nodes whose architecture artifact no longer exists."""
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    from src.application.verification.assurance_verification_page import (  # noqa: PLC0415
        verification_page,
        visible_verification,
    )
    from src.infrastructure.assurance.arch_ref_resolver import architecture_reference_report  # noqa: PLC0415
    from src.infrastructure.assurance.architecture_basis import shared_artifact_lookup  # noqa: PLC0415
    from src.infrastructure.assurance.reference_vocab import provisions_by_source  # noqa: PLC0415
    result = visible_verification(
        ctx.store, pol, basis=current_architecture_basis(), provisions=provisions_by_source(),
    )
    return _ok(
        {
            **verification_page(result, page),
            "visibility_limited": pol.scope().visibility_limited,
            "architecture_references": architecture_reference_report(ctx.store, pol, shared_artifact_lookup()),
        },
        AssuranceVerifyResponse,
    )


@read_router.get("/api/assurance/risk-register", response_model=AssuranceRiskRegisterResponse)
def assurance_risk_register(page: PageQuery) -> JSONResponse:
    """One page of the risk register this reader may see, by risk id."""
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    graph = exposed_graph(ctx.store, pol)
    return _ok(risk_register_page(graph.nodes, graph.edges, page), AssuranceRiskRegisterResponse)


# ── Baselines ─────────────────────────────────────────────────────────────────

@read_router.get("/api/assurance/baselines", response_model=AssuranceBaselineListResponse)
def list_baselines(page: PageQuery) -> JSONResponse:
    """One page of the sealed baselines this reader may see, newest first: each follows the analysis it
    was sealed for (`exposed_baselines`)."""
    ctx, pol = _policy()
    if pol.check_locked():
        raise _locked_response()
    return _ok(
        records_page(
            exposed_baselines(ctx.store, ctx.archive, pol), page,
            by=("created_at", "baseline_id"), direction="descending",
        ),
        AssuranceBaselineListResponse,
    )


# ── Architecture lens: assurance findings about one architecture element ─────

@read_router.get("/api/assurance/arch-artifacts/{arch_artifact_id}/lens",
    summary="Assurance findings about one architecture artifact", response_model=ArchLensResponse,
    response_model_exclude_unset=True)
def arch_lens(arch_artifact_id: str) -> dict[str, Any]:
    """Return assurance nodes that concern a given architecture artifact.

    Used by EntityDetailView / DiagramDetailView to show the assurance lens.
    Returns an empty result (not 404) when no references exist or store is locked,
    so the UI can distinguish locked from empty from truly unlocked.

    The id is canonicalised on the way in: the GUI navigates by the full slugged id while the
    store keys references on the stable form, and the filter below is an exact match. Compared
    raw, an element with assurance findings shows none. A promoted element is one element under its
    original id and its proxy's (`element_identity`).
    """
    ctx, pol = _policy()
    if pol.check_locked():
        return {
            "arch_artifact_id": arch_artifact_id,
            "locked": True,
            "nodes": [],
            "count": 0,
        }
    basis = current_architecture_basis()
    node_ids = nodes_referencing(arch_artifact_id, ctx.store.list_arch_refs(), basis.identity)
    all_visible, _ = pol.filter_nodes(ctx.store.list_nodes())
    visible = [n for n in all_visible if str(n["node_id"]) in node_ids]
    scope = pol.scope()
    return {
        "arch_artifact_id": arch_artifact_id,
        "locked": False,
        "nodes": visible,
        "count": len(visible),
        "visibility_limited": scope.visibility_limited,
        "failure_mode_summary": failure_mode_summary(
            arch_artifact_id, store=ctx.store, policy=pol, nodes=all_visible, basis=basis,
        ),
    }
