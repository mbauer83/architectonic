"""Diagram read and search endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from src.application.artifact_order import by_artifact_id, row_by_artifact_id
from src.application.artifacts.entity_references import diagram_reference_dicts
from src.application.artifacts.parsing import parse_diagram_source
from src.application.assurance.diagrams import assurance_surface_diagram_types
from src.application.modeling.proposal_standing import standing_subject
from src.application.record_sorting import DIAGRAM_SORT_ATTRS, ordered_listing
from src.application.response_shaping import page_body
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.viewpoints.diagram_purpose import addresses_stakeholder, diagram_purpose
from src.domain.paging import page_after, page_in_order
from src.infrastructure.app_bootstrap import complete_diagram_type_catalog
from src.infrastructure.rest.contracts.diagrams import (
    DiagramConnectionListResponse,
    DiagramContextResponse,
    DiagramDetailResponse,
    DiagramEntityListResponse,
    DiagramListResponse,
    DiagramReferenceListResponse,
    MatrixConfigResponse,
)
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._listing_query import ListingQuery
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_DIAGRAMS
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.diagrams._context import (
    diagram_context_payload,
    diagram_entities_and_puml,
    puml_contains,
)
from src.infrastructure.rest.routers.diagrams._edge_label import router as _edge_label_router
from src.infrastructure.rest.routers.diagrams._layout import router as _layout_router
from src.infrastructure.rest.routers.diagrams._matrix_write import router as _matrix_write_router
from src.infrastructure.rest.routers.diagrams._palette import router as _palette_router
from src.infrastructure.rest.routers.diagrams._parts import router as _parts_router
from src.infrastructure.rest.routers.diagrams._patch import router as _patch_router
from src.infrastructure.rest.routers.diagrams._portable import router as _portable_router
from src.infrastructure.rest.routers.diagrams._serving import router as _serving_router
from src.infrastructure.rest.routers.diagrams._sub_entity import router as _sub_entity_router
from src.infrastructure.rest.routers.diagrams._write import router as _write_router
from src.infrastructure.rest.routers.picture_reads import diagram_read

router = APIRouter()
router.include_router(_write_router)
router.include_router(_matrix_write_router)
router.include_router(_palette_router)
router.include_router(_edge_label_router)
router.include_router(_layout_router)
router.include_router(_parts_router)
router.include_router(_patch_router)
router.include_router(_serving_router)
router.include_router(_portable_router)
router.include_router(_sub_entity_router)


@router.get("/api/diagrams", tags=[TAG_DIAGRAMS], summary="List diagrams",
    response_model=DiagramListResponse)
def list_diagrams(
    page: PageQuery,
    listing: ListingQuery,
    diagram_type: str | None = None,
    status: str | None = None,
    group: str | None = None,
    scope: str | None = None,
    stakeholder: Annotated[str | None, Query(description=(
        "Only the diagrams for this stakeholder: an element's artifact id, or the words of a prose entry "
        "(compared without case). A diagram applying a viewpoint is for the viewpoint's stakeholders "
        "where it names none of its own."))] = None,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    store_projected = assurance_surface_diagram_types(complete_diagram_type_catalog())
    if diagram_type in store_projected:
        return page_body(page_in_order((), key=by_artifact_id, request=page))
    diagrams = s.get_repo().list_diagrams(diagram_type=diagram_type, status=status, group=group)
    diagrams = [d for d in diagrams if d.diagram_type not in store_projected]
    # Tier filtering happens BEFORE totals so `total` is the facet's count.
    if scope == "global":
        diagrams = [d for d in diagrams if s.is_global(d.path)]
    elif scope == "engagement":
        diagrams = [d for d in diagrams if not s.is_global(d.path)]
    if stakeholder:
        diagrams = [
            d for d in diagrams if addresses_stakeholder(diagram_purpose(d.extra, catalogs.viewpoints), stakeholder)
        ]
    standing_of = s.baseline_standing_reader()
    listed, ordering = ordered_listing(
        diagrams, fields=DIAGRAM_SORT_ATTRS, sort=listing.sort, order=listing.order,
        updated_since=listing.updated_since,
    )
    cut = page_after(listed, key=ordering.key, limit=page.limit, cursor=page.cursor, direction=ordering.direction)
    return {
        **page_body(cut),
        "items": [s.diagram_to_summary(d, standing=standing_of(standing_subject(d))) for d in cut.items],
    }


@router.get(
    "/api/diagrams/{artifact_id}",
    tags=[TAG_DIAGRAMS],
    summary="Read a diagram by id",
    response_model=DiagramDetailResponse,
    response_model_exclude_none=True,
    responses=READ_RESPONSES,
)
def read_diagram(
    artifact_id: str,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    return diagram_read(artifact_id, catalogs)


@router.get(
    "/api/matrices/{artifact_id}/config",
    tags=[TAG_DIAGRAMS],
    summary="Matrix diagram configuration",
    response_model=MatrixConfigResponse,
    responses=READ_RESPONSES,
)
def get_matrix_config(artifact_id: str) -> dict[str, Any]:
    """Return entity-ids, conn-type-configs, combined flag, and body for a matrix diagram.

    Addressed under ``/api/matrices`` because a matrix is a diagram of the matrix kind and this is
    the kind-specific projection of it — asking for the config of a non-matrix diagram is a 404, not
    an empty answer."""
    id = artifact_id
    repo = s.get_repo()
    diag_rec = repo.get_diagram(id)
    if diag_rec is None or diag_rec.diagram_type != "matrix":
        raise HTTPException(404, f"Matrix diagram not found: {id!r}")
    try:
        puml_source = diag_rec.path.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(500, f"Failed to read matrix diagram: {id!r}")
    parsed = parse_diagram_source(puml_source)
    fm = parsed["frontmatter"]
    raw_eids = fm.get("entity-ids")
    entity_ids = [str(x) for x in raw_eids] if isinstance(raw_eids, list) else []
    raw_from = fm.get("from-entity-ids")
    from_entity_ids = [str(x) for x in raw_from] if isinstance(raw_from, list) else None
    raw_to = fm.get("to-entity-ids")
    to_entity_ids = [str(x) for x in raw_to] if isinstance(raw_to, list) else None
    raw_configs = fm.get("conn-type-configs")
    conn_type_configs = (
        [
            {"conn_type": str(c.get("conn_type", "")), "active": bool(c.get("active", True))}
            for c in raw_configs
            if isinstance(c, dict)
        ]
        if isinstance(raw_configs, list)
        else []
    )
    raw_kws = fm.get("keywords")
    keywords = [str(k) for k in raw_kws] if isinstance(raw_kws, list) else []
    return {
        "artifact_id": diag_rec.artifact_id,
        "name": diag_rec.name,
        "status": diag_rec.status,
        "version": diag_rec.version,
        "keywords": keywords,
        "entity_ids": entity_ids,
        "from_entity_ids": from_entity_ids,
        "to_entity_ids": to_entity_ids,
        "conn_type_configs": conn_type_configs,
        "combined": bool(fm.get("combined", False)),
        "matrix_body": str(parsed["puml_body"]).strip(),
    }


@router.get(
    "/api/diagram-refs",
    tags=[TAG_DIAGRAMS],
    summary="Diagram references for a source/target pair",
    response_model=DiagramReferenceListResponse,
)
def get_diagram_refs(source_id: str, target_id: str, page: PageQuery) -> dict[str, Any]:
    """One page of the diagrams that draw both ends of a pair, by artifact id."""
    repo = s.get_repo()
    src = repo.get_entity(source_id)
    tgt = repo.get_entity(target_id)
    drawing = [] if not src or not tgt or not src.display_alias or not tgt.display_alias else [
        d for d in repo.list_diagrams() if puml_contains(d, src.display_alias, tgt.display_alias)
    ]
    cut = page_in_order(drawing, key=by_artifact_id, request=page)
    return {**page_body(cut), "items": diagram_reference_dicts(cut.items)}


@router.get(
    "/api/diagrams/{artifact_id}/entities",
    tags=[TAG_DIAGRAMS],
    summary="Entities placed on a diagram",
    response_model=DiagramEntityListResponse,
    response_model_exclude_none=True,
    responses=READ_RESPONSES,
)
def get_diagram_entities(
    artifact_id: str,
    page: PageQuery,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """One page of the entities placed on a diagram, by artifact id."""
    repo = s.get_repo()
    diag_rec = repo.get_diagram(artifact_id)
    if diag_rec is None:
        raise HTTPException(404, f"Diagram not found: {artifact_id!r}")
    entities, _puml = diagram_entities_and_puml(diag_rec, catalogs)
    return page_body(page_in_order(entities, key=row_by_artifact_id, request=page))


@router.get(
    "/api/diagrams/{artifact_id}/connections",
    tags=[TAG_DIAGRAMS],
    summary="Connections drawn on a diagram",
    response_model=DiagramConnectionListResponse,
    response_model_exclude_none=True,
    responses=READ_RESPONSES,
)
def get_diagram_connections(
    artifact_id: str,
    page: PageQuery,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """One page of the connections drawn on a diagram, by artifact id."""
    repo = s.get_repo()
    diag_rec = repo.get_diagram(artifact_id)
    if diag_rec is None:
        raise HTTPException(404, f"Diagram not found: {artifact_id!r}")
    connections = diagram_context_payload(diag_rec, catalogs)["connections"]
    return page_body(page_in_order(connections, key=row_by_artifact_id, request=page))


@router.get(
    "/api/diagrams/{artifact_id}/context",
    tags=[TAG_DIAGRAMS],
    summary="Diagram with its resolved context",
    response_model=DiagramContextResponse,
    response_model_exclude_none=True,
    responses=READ_RESPONSES,
)
def get_diagram_context(
    artifact_id: str,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    repo = s.get_repo()
    diag_rec = repo.get_diagram(artifact_id)
    if diag_rec is None:
        raise HTTPException(404, f"Diagram not found: {artifact_id!r}")
    return diagram_context_payload(diag_rec, catalogs)
