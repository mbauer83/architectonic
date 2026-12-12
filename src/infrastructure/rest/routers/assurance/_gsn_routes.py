"""Unlock-gated HTTP endpoints for the GSN view of an analysis: draft, render, publish, read back.

Split out of ``_assurance_analysis_routes`` when that file crossed the 350-line limit, and the seam is
a real one rather than a convenience: an analysis is the aggregate, and GSN is one *view* of it —
drafted from the same nodes and edges, drawn, and then published outside the store. Nothing here
mutates the analysis.

Publishing is the one operation on this surface that leaves the confidential boundary, which is why
``publishable`` is derived rather than asserted and why a refusal carries the effective classification
that caused it.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from src.application.assurance.exposed_graph import ExposedGraph
from src.application.assurance.exposure import Visible
from src.application.assurance.gsn import build_gsn_draft, list_publications, record_publication
from src.application.response_shaping import records_page
from src.application.verification._issue_serialization import diagnostic_texts
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.rest.contracts.assurance_gsn import (
    GsnDraftResponse,
    GsnPublicationRecordedResponse,
    GsnRenderedResponse,
)
from src.infrastructure.rest.contracts.assurance_signals import GsnPublicationListResponse
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    ClassificationNotPublishableDetails,
    NotConfiguredDetails,
)
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_ARGUMENTS
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.assurance._http import (
    analysis_view,
    build_policy,
    locked_response,
    not_found_response,
    ok,
)

gsn_router = APIRouter(tags=[TAG_ASSURANCE_ARGUMENTS])


class GsnPublicationBinding(BaseModel):
    assurance_node_id: str
    gsn_node_id: str


class RecordGsnPublicationBody(BaseModel):
    """The analysis is the path; the body names only what is being published."""

    model_config = ConfigDict(extra="forbid")

    diagram_id: str
    source_bindings: list[GsnPublicationBinding] = Field(default_factory=list)


def _node_ids(graph: ExposedGraph) -> frozenset[str]:
    return frozenset(str(node.get("node_id", "")) for node in graph.nodes)


@gsn_router.get("/api/assurance/analyses/{analysis_id}/gsn/draft",
    response_model=GsnDraftResponse)
def gsn_draft(analysis_id: str) -> JSONResponse:
    if build_policy()[1].check_locked():
        raise locked_response()
    view = analysis_view(analysis_id)
    if not isinstance(view.analysis, Visible):
        raise not_found_response()
    # Whether anything of the analysis was withheld, not how much: it decides ``publishable``, and
    # the cardinality of what a reader cannot see is not theirs to learn.
    visibility_limited = view.graph.visibility_limited
    result = build_gsn_draft(view.ctx.store, analysis_id=analysis_id, graph=view.graph)
    if result is None:
        raise not_found_response()
    return ok({
        **result,
        "publishable": bool(result["publishable"]) and not visibility_limited,
        "visibility_limited": visibility_limited,
    }, GsnDraftResponse)


@gsn_router.get("/api/assurance/analyses/{analysis_id}/gsn/rendered",
    response_model=GsnRenderedResponse)
def gsn_rendered(analysis_id: str) -> JSONResponse:
    from src.infrastructure.rendering.diagram_builder import (  # noqa: PLC0415
        generate_puml_body,
        render_puml_svg,
    )
    from src.infrastructure.rest.routers import state  # noqa: PLC0415

    if build_policy()[1].check_locked():
        raise locked_response()
    view = analysis_view(analysis_id)
    if not isinstance(view.analysis, Visible):
        raise not_found_response()
    # Whether anything of the analysis was withheld, not how much: it decides ``publishable``, and
    # the cardinality of what a reader cannot see is not theirs to learn.
    visibility_limited = view.graph.visibility_limited
    result = build_gsn_draft(view.ctx.store, analysis_id=analysis_id, graph=view.graph)
    if result is None:
        raise not_found_response()
    repo_root = state.maybe_engagement_root()
    if repo_root is None:
        raise ApiError(
            500,
            "not_configured",
            "No engagement repository is configured, so there is nothing to render against.",
            NotConfiguredDetails(
                capability="engagement-repository",
                remedy="Start the backend with an engagement repository root.",
            ),
        )
    puml = generate_puml_body(
        f"GSN {analysis_id}",
        [],
        [],
        diagram_type="gsn",
        repo_root=repo_root,
        diagram_entities=result["diagram_entities"],  # type: ignore[arg-type]
    )
    svg, warnings = render_puml_svg(puml, repo_root, "gsn")
    return ok({
        "svg": svg,
        "warnings": diagnostic_texts(warnings, (repo_root,)),
        **result,
        "publishable": bool(result["publishable"]) and not visibility_limited,
        "visibility_limited": visibility_limited,
    }, GsnRenderedResponse)


@gsn_router.get("/api/assurance/analyses/{analysis_id}/gsn/publications",
    response_model=GsnPublicationListResponse)
def list_gsn_publications(analysis_id: str, page: PageQuery) -> JSONResponse:
    """What this analysis has been published to, read back from the bindings recording left.

    New in this release: recording a publication was possible and reading it back was not, so the
    only way to learn whether an assurance case had been published was to look at a diagram and infer
    it. 404 for an analysis the reader may not see, like every other route here — listing publications
    of something whose existence is withheld would confirm it exists.
    """
    if build_policy()[1].check_locked():
        raise locked_response()
    view = analysis_view(analysis_id)
    if not isinstance(view.analysis, Visible):
        raise not_found_response()
    publications = list_publications(
        view.ctx.store, analysis_id=analysis_id, visible_node_ids=_node_ids(view.graph),
    )
    return ok({
        **records_page(publications, page, by=("diagram_id",)),
        "visibility_limited": view.policy.scope().visibility_limited,
    })


@gsn_router.post("/api/assurance/analyses/{analysis_id}/gsn/publications",
    response_model=GsnPublicationRecordedResponse)
def record_gsn_publication(analysis_id: str, body: RecordGsnPublicationBody) -> JSONResponse:
    """Record that this analysis's argument has been published to a diagram.

    A refusal is the typed envelope, not a 2xx carrying ``{"error": ...}``. This route was the last one
    on the surface still answering in that older shape: a client branching on ``detail.code`` fell
    through on the one refusal this operation actually makes — an argument too sensitive to publish.
    """
    from src.infrastructure.rest.routers import state  # noqa: PLC0415

    if build_policy()[1].check_locked():
        raise locked_response()
    view = analysis_view(analysis_id)
    if not isinstance(view.analysis, Visible) or state.get_repo().get_diagram(body.diagram_id) is None:
        raise not_found_response()
    result = run_write(lambda: record_publication(
        view.ctx.store,
        view.ctx.archive,
        analysis_id=analysis_id,
        diagram_id=body.diagram_id,
        source_bindings=[binding.model_dump() for binding in body.source_bindings],
        visible_node_ids=_node_ids(view.graph),
    ))
    error = result.get("error")
    if error == "analysis_not_found":
        raise not_found_response()
    if error == "classification_not_publishable":
        seen = result.get("effective_tlp")
        raise ApiError(
            409,
            "classification_not_publishable",
            "The argument reasons over content too sensitive to publish."
            if seen else "The argument reasons over content outside your view that is too sensitive to publish.",
            ClassificationNotPublishableDetails(effective_tlp=str(seen) if seen else None),
        )
    return ok(result, GsnPublicationRecordedResponse)
