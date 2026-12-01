"""Artifact search endpoints (full-text and reference/linking search)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from fastapi import APIRouter, Depends, Request

from src.application.entity_type_predicates import is_assurance_entity_type, is_internal_entity_type
from src.application.modeling.proposal_standing import standing_subject
from src.application.repository_confinement import repository_path
from src.application.response_shaping import page_body
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.baseline_standing import BASELINE_STANDING
from src.domain.paging import SortKey, page_after, page_of_ranking, ranking_depth
from src.infrastructure.rest.contracts.catalog import EntityTaxonomyResponse
from src.infrastructure.rest.contracts.search import (
    DisplaySearchResponse,
    ReferenceSearchResponse,
)
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._global_search import (
    prioritize_global_hits,
    visible_diagram_entity_types,
)
from src.infrastructure.rest.routers._openapi import (
    TAG_DOCUMENTS,
    TAG_ENTITIES,
    TAG_TAXONOMY,
)
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers.entities._filter import EntityFilter

logger = logging.getLogger(__name__)


router = APIRouter()


def _reference_position(query: str) -> Callable[[Mapping[str, Any]], SortKey]:
    """A reference hit's place: exact match, then prefix, then the rest, each by name — and the artifact
    id last, so the order is total and a cursor over it neither skips nor repeats a hit."""
    q = query.strip().lower()

    def position(hit: Mapping[str, Any]) -> SortKey:
        name, artifact_id = str(hit["name"]), str(hit["artifact_id"])
        name_lc, id_lc = name.lower(), artifact_id.lower()
        tier = (
            "3" if not q
            else "0" if q in (name_lc, id_lc)
            else "1" if name_lc.startswith(q) or id_lc.startswith(q)
            else "2"
        )
        return (tier, name_lc, artifact_id)

    return position


def _try_assurance_hits(q: str, limit: int) -> list[dict[str, Any]]:
    """Return assurance search hits when the store is unlocked; silent empty on any failure."""
    try:
        from src.application.assurance.exposure import AssuranceExposurePolicy  # noqa: PLC0415
        from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context  # noqa: PLC0415
        ctx = get_assurance_context()
        pol = AssuranceExposurePolicy(ctx.max_classification, ctx.is_available())
        if pol.check_locked():
            return []
        raw = ctx.store.search_nodes(q.strip(), limit=limit * 2)
        visible, _ = pol.filter_nodes(raw)
        return [
            {
                "score": 1.0,
                "record_type": "assurance-node",
                "artifact_id": str(n["node_id"]),
                "name": str(n.get("name", "")),
                "artifact_type": str(n.get("node_type", "")),
                "status": str(n.get("status", "")),
            }
            for n in visible[:limit]
        ]
    except Exception:  # noqa: BLE001
        logger.debug("Assurance search unavailable for global merge", exc_info=False)
        return []


@router.get("/api/artifact-search", tags=[TAG_ENTITIES], summary="Display-oriented artifact search",
    response_model=DisplaySearchResponse)
def search_artifacts(
    q: str,
    page: PageQuery,
    include_entities: bool = True,
    include_connections: bool = False,
    include_diagrams: bool = True,
    include_documents: bool = True,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """One page of the candidates, cut by rank: architecture hits in the search's order, then the
    assurance store's, which a reader reaches by following the cursor past the last architecture hit."""
    depth = ranking_depth(page.limit, page.cursor)
    repo = s.get_repo()
    result = repo.search_artifacts(
        q,
        limit=depth,
        include_entities=include_entities,
        include_connections=include_connections,
        include_diagrams=include_diagrams,
        include_documents=include_documents,
        # See `_display_search`: this feeds a dropdown of things to reference, not a search.
        # A pad is a container and even less referenceable than a note: offering one where an
        # entity is wanted is an obvious wrong answer.
        include_scratchpads=False,
        include_scratchpad_notes=False,
        visible_diagram_entity_types=visible_diagram_entity_types(catalogs),
    )
    hits: list[dict[str, Any]] = [
        {
            "score": h.score,
            "record_type": h.record_type,
            "artifact_id": getattr(h.record, "artifact_id", ""),
            "name": getattr(h.record, "name", getattr(h.record, "title", "")),
            "status": getattr(h.record, "status", ""),
        }
        for h in prioritize_global_hits(result.hits)[:depth]
    ]
    ranked = [*hits, *_try_assurance_hits(q, depth)][:depth]
    cut = page_of_ranking(ranked, limit=page.limit, cursor=page.cursor)
    return {"query": result.query, **page_body(cut), "items": list(cut.items)}


@router.get("/api/reference-search", tags=[TAG_DOCUMENTS], summary="Search entities for document references",
    response_model=ReferenceSearchResponse)
def search_reference_artifacts(
    q: str = "",
    kind: str | None = None,
    domains: str | None = None,
    entity_types: str | None = None,
    doc_types: str | None = None,
    *,
    page: PageQuery,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    repo = s.get_repo()
    entity_filter = EntityFilter.from_params(domains=domains, entity_types=entity_types)
    selected_doc_types = {v.strip() for v in (doc_types or "").split(",") if v.strip()}
    q_lc = q.strip().lower()
    hits: list[dict[str, Any]] = []

    standing_of = s.baseline_standing_reader()
    roots = repo.repo_roots
    if kind in (None, "entity"):
        for entity in repo.list_entities():
            if not entity_filter.matches(entity, ontology=catalogs.ontology):
                continue
            if q_lc and q_lc not in entity.name.lower() and q_lc not in entity.artifact_id.lower():
                continue
            hits.append({
                "artifact_id": entity.artifact_id,
                "record_type": "entity",
                "name": entity.name,
                "status": entity.status,
                "path": repository_path(entity.path, roots),
                "domain": entity.domain,
                "artifact_type": entity.artifact_type,
                "is_global": s.is_global(entity.path),
                BASELINE_STANDING: standing_of(standing_subject(entity)).to_mapping(),
            })

    if kind in (None, "diagram"):
        for diagram in repo.list_diagrams():
            domain = catalogs.diagram_types.diagram_type_domain(diagram.diagram_type)
            if entity_filter.domains and (domain is None or domain not in entity_filter.domains):
                continue
            if q_lc and q_lc not in diagram.name.lower() and q_lc not in diagram.artifact_id.lower():
                continue
            hits.append({
                "artifact_id": diagram.artifact_id,
                "record_type": "diagram",
                "name": diagram.name,
                "status": diagram.status,
                "path": repository_path(diagram.path, roots),
                "diagram_type": diagram.diagram_type,
                "domain": domain,
                BASELINE_STANDING: standing_of(standing_subject(diagram)).to_mapping(),
            })

    if kind in (None, "document"):
        for document in repo.list_documents():
            if selected_doc_types and document.doc_type not in selected_doc_types:
                continue
            if q_lc and q_lc not in document.title.lower() and q_lc not in document.artifact_id.lower():
                continue
            hits.append({
                "artifact_id": document.artifact_id,
                "record_type": "document",
                "name": document.title,
                "status": document.status,
                "path": repository_path(document.path, roots),
                "doc_type": document.doc_type,
                "sections": list(document.sections),
                BASELINE_STANDING: standing_of(standing_subject(document)).to_mapping(),
            })

    position = _reference_position(q)
    cut = page_after(sorted(hits, key=position), key=position, limit=page.limit, cursor=page.cursor)
    return {"query": q, **page_body(cut), "items": list(cut.items)}


@router.get("/api/entity-taxonomy", tags=[TAG_TAXONOMY], summary="Entity taxonomy tree",
    response_model=EntityTaxonomyResponse)
def get_entity_taxonomy(
    request: Request,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    scope: str | None = None,
    meta_ontology: str | None = None,
    group: str | None = None,
) -> dict[str, Any]:
    from src.infrastructure.app_bootstrap import (  # noqa: PLC0415
        module_registry_from_app,
        resolve_meta_ontology_artifact_types,
    )

    registry = module_registry_from_app(request.app)
    repo = s.get_repo()
    # Keep taxonomy aligned with /api/entities: diagram-owned nodes are queryable by diagram
    # tooling but are not standalone model catalog entries.
    entities = [e for e in repo.list_entities(group=group) if e.host_diagram_id is None]
    if scope == "global":
        _cat = catalogs
        entities = [
            e for e in entities
            if s.is_global(e.path)
            and not is_internal_entity_type(e.artifact_type, _cat.ontology)
            and not is_assurance_entity_type(e.artifact_type, _cat.module_catalog)
        ]
    elif scope == "engagement":
        _cat = catalogs
        entities = [
            e for e in entities
            if not s.is_global(e.path)
            and not is_internal_entity_type(e.artifact_type, _cat.ontology)
            and not is_assurance_entity_type(e.artifact_type, _cat.module_catalog)
        ]
    else:
        _cat = catalogs
        entities = [
            e for e in entities
            if not is_internal_entity_type(e.artifact_type, _cat.ontology)
            and not is_assurance_entity_type(e.artifact_type, _cat.module_catalog)
        ]

    allowed_types = resolve_meta_ontology_artifact_types(meta_ontology or "", registry)
    if allowed_types is not None:
        entities = [e for e in entities if e.artifact_type in allowed_types]

    domain_type_counts: dict[str, dict[str, int]] = {}
    for entity in entities:
        domain = entity.domain or ""
        tc = domain_type_counts.setdefault(domain, {})
        tc[entity.artifact_type] = tc.get(entity.artifact_type, 0) + 1

    ordered = registry.domain_order()
    extra = [d for d in domain_type_counts if d not in ordered]
    domains = []
    for domain_name in ordered + extra:
        tc = domain_type_counts.get(domain_name, {})
        if not tc:
            continue
        types = [{"name": t, "count": c} for t, c in sorted(tc.items())]
        domains.append({"name": domain_name, "count": sum(tc.values()), "types": types})
    return {"domains": domains}
