"""The styled projection of a viewpoint execution, for the GUI: which items it shows and how it paints them.

Its own module beside the execution routes (`router.py`), which it shares a request with and which
the line-length policy holds to its size. It answers for the items an execution with the same
``limit`` and ``connection_limit`` returns (`projection_retention`), not for the whole population.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException

from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._issue_serialization import told_answer
from src.application.viewpoints.evaluate_viewpoint import UnknownViewpointSlugError, project_viewpoint_repository
from src.application.viewpoints.parameter_binding import ViewpointParameterError
from src.application.viewpoints.projection_retention import entity_limit
from src.config.viewpoints_settings import viewpoints_execution_max_connections, viewpoints_execution_max_entities
from src.domain.relationships.relationship_reachability import DerivationLimitError
from src.domain.viewpoints.viewpoint_binding_evaluation import BindingCardinalityError
from src.infrastructure.assurance.signal_attribute_capability import composed_signal_attribute_capability
from src.infrastructure.rest.contracts.viewpoint_projection import ViewpointProjectionResponse
from src.infrastructure.rest.routers import _failures as failures
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import TAG_VIEWPOINTS
from src.infrastructure.rest.routers.viewpoints._freshness import fresh_viewpoints_runtime_catalogs_dependency
from src.infrastructure.rest.routers.viewpoints._request_parsing import parse_presentation, parse_query
from src.infrastructure.viewpoints_snapshot import configured_registry_snapshot

projection_router = APIRouter()


@projection_router.post(
    "/api/viewpoints/execute-projection", tags=[TAG_VIEWPOINTS], summary="Execute a viewpoint projection",
    response_model=ViewpointProjectionResponse)
def execute_viewpoint_projection(
    slug: Annotated[str | None, Body()] = None,
    query: Annotated[dict[str, object] | None, Body()] = None,
    limit: Annotated[int | None, Body()] = None,
    connection_limit: Annotated[int | None, Body()] = None,
    parameters: Annotated[dict[str, object] | None, Body()] = None,
    presentation: Annotated[dict[str, object] | None, Body()] = None,
    catalogs: RuntimeCatalogs = Depends(fresh_viewpoints_runtime_catalogs_dependency),
) -> dict[str, object]:
    """Return GUI projection items with style tokens for the items an execution with the same
    ``limit`` returns — the same entities, primary before expanded, and the connections between
    them — with the population's totals and whether it was cut. An optional ``presentation``
    overrides styling/columns ephemerally (inline query, or slug override)."""
    if (slug is None) == (query is None):
        raise HTTPException(400, "exactly one of 'slug' or 'query' must be provided")
    parsed_query = parse_query(query)
    parsed_presentation = parse_presentation(presentation)
    repo = s.get_repo()
    registries = configured_registry_snapshot(catalogs, repo.repo_roots)
    index_generation = repo.read_model_version().generation
    max_entities = viewpoints_execution_max_entities()
    try:
        retained = project_viewpoint_repository(
            slug,
            parsed_query,
            catalog=catalogs.viewpoints,
            read_access=repo,
            registries=registries,
            parameters=parameters,
            signal_capability=composed_signal_attribute_capability(),
            presentation=parsed_presentation,
            limit=entity_limit(limit, default=max_entities, maximum=max_entities),
            connection_limit=entity_limit(
                connection_limit, default=viewpoints_execution_max_connections(),
                maximum=viewpoints_execution_max_connections(),
            ),
        )
    except UnknownViewpointSlugError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ViewpointParameterError as exc:
        raise failures.parameter_error(exc) from exc
    except BindingCardinalityError as exc:
        raise failures.binding_cardinality(exc) from exc
    except DerivationLimitError as exc:
        raise failures.derivation_limit(str(exc)) from exc
    # Same provenance contract as /execute: consumers correlating an execution result
    # with its styled projection can verify both came from the same model snapshot.
    return {
        "applied": True, "index_generation": index_generation, **told_answer(retained.projection, s.configured_roots()),
        "total_entity_count": retained.total_entity_count,
        "total_connection_count": retained.total_connection_count,
        "returned_entity_count": retained.returned_entity_count,
        "returned_connection_count": retained.returned_connection_count,
        "truncated": retained.truncated,
        "entity_limit": retained.entity_limit,
        "connection_limit": retained.connection_limit,
    }
