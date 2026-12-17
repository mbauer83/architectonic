"""``EvaluateViewpoint``: the one use case that resolves a viewpoint
(by slug, or an ad-hoc query) and executes it against the live model, wrapping repository
projection in the execution result. REST and both MCP tools call
this — none re-implement evaluation.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from src.application.viewpoints.execution_result import (
    ConnectionItemSummary,
    EntityItemSummary,
    Membership,
    ViewpointExecutionResult,
)
from src.application.viewpoints.ports import RepositoryReadAccess, SignalAttributeCapability
from src.application.viewpoints.prepare_environment import prepare_query_environment
from src.application.viewpoints.projection_retention import (
    RetainedProjection,
    connection_ends,
    entity_limit,
    projection_anchor_distances,
    retained_connection_ids,
    retained_projection,
    retention_order,
)
from src.application.viewpoints.reference_report_cache import cached_reference_report
from src.application.viewpoints.repository_projection import project_repository
from src.application.viewpoints.result_aggregation import aggregation_for_result
from src.application.viewpoints.result_summaries import matrix_axis_ids, modelled_standing
from src.application.viewpoints.trace_execution import evaluate_declared_trace_table
from src.application.viewpoints.viewpoint_resolution import (
    UnknownViewpointSlugError as UnknownViewpointSlugError,  # re-exported: this module is the facade
)
from src.application.viewpoints.viewpoint_resolution import (
    resolve_viewpoint_definition,
)
from src.domain.clock import utc_now_iso
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.relationships.relationship_enumerations import RelationshipEnumerations
from src.domain.viewpoints.viewpoint_aggregation import AggregateConnection
from src.domain.viewpoints.viewpoint_condition_validation import RegistrySnapshot
from src.domain.viewpoints.viewpoint_deadline import ViewpointDeadline
from src.domain.viewpoints.viewpoint_deadline import (
    ViewpointExecutionTimeoutError as ViewpointExecutionTimeoutError,
)
from src.domain.viewpoints.viewpoint_projection import drift_warnings
from src.domain.viewpoints.viewpoint_reference_report import reference_report_warnings
from src.domain.viewpoints.viewpoint_summary import render_query_summary
from src.domain.viewpoints.viewpoint_target_population import declared_target_types, summarize_target_population
from src.domain.viewpoints.viewpoints import (
    ExecutableViewpointQuery,
    PresentationSpec,
    ViewpointCatalog,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ViewpointExecutionRequest:
    """Exactly one of ``slug``/``query`` is set: a catalog definition, or an ad-hoc query
    with no identity/provenance. ``limit`` is entity-denominated; ``None`` defers to
    the caller-supplied default. ``presentation`` is an optional, additive override on
    BOTH paths: supplied with a ``query`` it is the inline presentation; supplied with a
    ``slug`` it swaps the saved definition's presentation for this execution only (never
    persisted). Omitting it preserves the pre-existing contract — the saved definition's
    own presentation for a slug, exploration for a bare query."""

    slug: str | None = None
    query: ExecutableViewpointQuery | None = None
    limit: int | None = None
    parameters: Mapping[str, object] | None = None
    presentation: PresentationSpec | None = None
    #: Of the connections between the returned entities, at most this many; ``None`` defers to the
    #: caller-supplied default, and either is capped by the hard limit.
    connection_limit: int | None = None


def _dropped_entity_id_anchors(
    query: ExecutableViewpointQuery | None,
    supplied: Mapping[str, object] | None,
    bound: Mapping[str, object],
) -> tuple[tuple[str, str], ...]:
    """Supplied ``entity-id`` parameters that ``bind_parameters`` silently dropped because
    their value resolves to no live entity — the anchor loss I-R1 requires be surfaced
    rather than left to widen the result unremarked (a dropped anchor is a BROKEN reference,
    never an unused optional filter)."""
    if query is None or not supplied:
        return ()
    declared = {parameter.name: parameter for parameter in query.parameters}
    return tuple(
        (name, value)
        for name, value in supplied.items()
        if (parameter := declared.get(name)) is not None
        and parameter.value_type == "entity-id"
        and name not in bound
        and isinstance(value, str)
    )


def project_viewpoint_repository(
    slug: str | None,
    query: ExecutableViewpointQuery | None,
    *,
    catalog: ViewpointCatalog,
    read_access: RepositoryReadAccess,
    registries: RegistrySnapshot,
    parameters: Mapping[str, object] | None = None,
    signal_capability: SignalAttributeCapability | None = None,
    presentation: PresentationSpec | None = None,
    limit: int,
    connection_limit: int,
) -> RetainedProjection:
    """GUI-only repository-context ``ViewpointProjection`` carrying
    per-item style tokens — the styled sibling of ``evaluate_viewpoint``'s deliberately
    unstyled execution result. Never called by MCP: the boundary keeps
    style tokens out of the MCP/REST-shared execution-result contract, so this is a
    separate GUI-only entry point over the same ``project_repository`` service the
    execution result already uses internally.

    Cut to the items an execution bounded by `limit` returns (`projection_retention`): the GUI
    paints an execution with it, and whole it grew with the repository.
    """
    registries = replace(registries, derivations=RelationshipEnumerations())
    definition, _, _ = resolve_viewpoint_definition(slug, query, catalog=catalog, presentation=presentation)
    prepared = prepare_query_environment(
        definition, parameters, read_access, registries, signal_capability,
    )
    projection = project_repository(
        prepared.executable_definition,
        read_access=read_access,
        registries=registries,
        scope_filter=definition.scope if prepared.scope_derived else None,
        environment=prepared.environment,
        candidate_entity_ids=prepared.entity_candidates,
        deferred_derived=prepared.deferred_derived,
        deferred_signal=prepared.deferred_signal,
        signal_capability=signal_capability,
        signal_warnings=(prepared.signal_warning,) if prepared.signal_warning else (),
    )
    distances = projection_anchor_distances(projection, prepared.anchor_ids)
    return retained_projection(projection, limit, connection_limit, read_access, distances=distances)


def evaluate_viewpoint(
    request: ViewpointExecutionRequest,
    *,
    catalog: ViewpointCatalog,
    read_access: RepositoryReadAccess,
    registries: RegistrySnapshot,
    index_generation: int | None,
    max_entities: int,
    default_limit: int,
    timeout_seconds: float,
    max_connections: int,
    default_connection_limit: int | None = None,
    default_legibility_budget: int = 100,
    signal_capability: SignalAttributeCapability | None = None,
    now: Callable[[], float] = time.monotonic,
) -> ViewpointExecutionResult:
    deadline = ViewpointDeadline(now, now(), timeout_seconds)
    # One enumeration of derived relationships per bounds, shared by every term of this execution and no other.
    registries = replace(registries, deadline=deadline, derivations=RelationshipEnumerations())
    deadline.check()

    definition, slug, version = resolve_viewpoint_definition(
        request.slug, request.query, catalog=catalog, presentation=request.presentation
    )
    prepared = prepare_query_environment(
        definition, request.parameters, read_access, registries, signal_capability,
    )
    executable_definition, scope_derived = prepared.executable_definition, prepared.scope_derived

    limit = entity_limit(request.limit, default=default_limit, maximum=max_entities)
    connection_limit = entity_limit(
        request.connection_limit,
        default=max_connections if default_connection_limit is None else default_connection_limit,
        maximum=max_connections,
    )

    projection = project_repository(
        executable_definition,
        read_access=read_access,
        registries=registries,
        scope_filter=definition.scope if scope_derived else None,
        environment=prepared.environment,
        candidate_entity_ids=prepared.entity_candidates,
        deferred_derived=prepared.deferred_derived,
        deferred_signal=prepared.deferred_signal,
        signal_capability=signal_capability,
        signal_warnings=(prepared.signal_warning,) if prepared.signal_warning else (),
    )

    distances = projection_anchor_distances(projection, prepared.anchor_ids)
    primary_ids, expanded_ids = retention_order(projection, distances)
    derived_match_hops_by_id = {
        item.item_id: item.derived_match_hops
        for item in projection.items
        if item.item_kind == "entity" and item.derived_match_hops is not None
    }
    column_values_by_id = {
        item.item_id: item.column_values
        for item in projection.items
        if item.item_kind == "entity" and item.column_values is not None
    }
    total_entity_count = len(primary_ids) + len(expanded_ids)
    retained_ids = (primary_ids + expanded_ids)[:limit]
    retained_id_set = frozenset(retained_ids)
    retained_connection_set = retained_connection_ids(projection, retained_id_set, connection_limit, read_access)
    membership_by_id: dict[str, Membership] = {entity_id: "primary" for entity_id in primary_ids}
    membership_by_id.update({entity_id: "expanded" for entity_id in expanded_ids})

    connection_items = [item for item in projection.items if item.item_kind == "connection"]
    total_connection_count = len(connection_items)

    aggregate_connections: list[AggregateConnection] = []
    connection_summaries: list[ConnectionItemSummary] = []
    for item in connection_items:
        deadline.check()
        ends = connection_ends(item, read_access)
        connection = read_access.get_connection(item.item_id)
        connection_type = connection.conn_type if connection is not None else item.connection_type
        if ends is None or connection_type is None:
            continue
        source, target = ends
        # Aggregation reads the COMPLETE population — collected before the retained-set
        # cut, or a truncated-then-aggregated result would masquerade as an overview.
        aggregate_connections.append(
            AggregateConnection(
                connection_id=item.item_id,
                source=source,
                target=target,
                connection_type=connection_type,
                certainty=item.certainty,
            )
        )
        if item.item_id not in retained_connection_set:
            continue
        connection_summaries.append(
            ConnectionItemSummary(
                id=item.item_id,
                type=connection_type,
                source=source,
                target=target,
                certainty=item.certainty,
                hops=item.hops,
                via_connection_ids=item.via_connection_ids,
                relationship_standing=modelled_standing(connection, read_access, registries),
            )
        )
    connection_summaries.sort(key=lambda summary: summary.id)

    retained_entities: list[EntityRecord] = []
    entity_summaries: list[EntityItemSummary] = []
    for entity_id in retained_ids if prepared.anchor_ids else sorted(retained_ids):
        deadline.check()
        record = read_access.get_entity(entity_id)
        if record is None:
            continue
        retained_entities.append(record)
        entity_summaries.append(
            EntityItemSummary(
                id=record.artifact_id,
                name=record.name,
                type=record.artifact_type,
                specialization_slugs=record.specializations,
                group=record.group,
                domain=record.domain,
                membership=membership_by_id[entity_id],
                status=record.status,
                version=record.version,
                column_values=column_values_by_id.get(entity_id),
                anchor_modeled_distance=distances.get(entity_id),
                matched_via_derived_hops=derived_match_hops_by_id.get(entity_id),
            )
        )

    matrix_axes, matrix_drift = matrix_axis_ids(
        executable_definition.presentation, retained_entities, read_access=read_access, registries=registries
    )
    # Reference integrity (I-R1: broken ≠ inactive). Broken references are reported LOUDLY
    # and suppress absence claims; they are never allowed to silently widen or narrow a
    # result unremarked. Attribute-path breakage is already carried by the drift warnings
    # above, so reference_report_warnings omits it — but suppression keys off the FULL report.
    reference_breakage = cached_reference_report(
        definition, registries=registries, read_access=read_access, index_generation=index_generation
    )
    dropped_anchors = _dropped_entity_id_anchors(
        executable_definition.query, request.parameters, prepared.environment.parameters
    )
    warnings = (
        tuple(projection.warnings)
        + drift_warnings(frozenset(matrix_drift))
        + reference_report_warnings(reference_breakage)
        + tuple(
            f"anchor parameter '{name}': entity '{value}' no longer exists — anchoring is degraded"
            for name, value in dropped_anchors
        )
    )
    references_broken = bool(reference_breakage) or bool(dropped_anchors)

    aggregation = aggregation_for_result(
        executable_definition.presentation,
        total_entity_count=total_entity_count,
        population_entity_ids=tuple(primary_ids + expanded_ids),
        aggregate_connections=tuple(aggregate_connections),
        read_access=read_access,
        default_legibility_budget=default_legibility_budget,
        returned_entity_ids=retained_id_set,
    )

    target_types = declared_target_types(definition, registries.entity_type_infos)
    # A broken reference forbids any absence claim: a query that cannot resolve what it
    # references must never read as "nothing is missing" (same discipline as an unknown
    # target population). Suppression keys off the full report, including attribute paths.
    target_population = (
        summarize_target_population(
            target_types,
            (
                record.artifact_type
                for item in projection.items
                if item.item_kind == "entity" and (record := read_access.get_entity(item.item_id)) is not None
            ),
            registries.entity_type_infos,
        )
        if target_types is not None and not references_broken
        else None
    )

    query = executable_definition.query
    assert query is not None
    trace_table = evaluate_declared_trace_table(
        query, tuple(primary_ids), read_access=read_access, registries=registries,
        bound_parameters=prepared.environment.parameters, limit=limit,
    )
    result = ViewpointExecutionResult(
        slug=slug,
        version=version,
        query_schema=query.query_schema if query is not None else ExecutableViewpointQuery().query_schema,
        repo_scope=query.repo_scope if query is not None else "both",
        executed_at=utc_now_iso(),
        index_generation=index_generation,
        entities=tuple(entity_summaries),
        connections=tuple(connection_summaries),
        total_entity_count=total_entity_count,
        returned_entity_count=len(retained_id_set),
        total_connection_count=total_connection_count,
        returned_connection_count=len(connection_summaries),
        truncated=(len(retained_id_set), len(connection_summaries)) != (total_entity_count, total_connection_count),
        entity_limit=limit,
        connection_limit=connection_limit,
        matrix_axes=matrix_axes,
        warnings=warnings,
        duration_ms=deadline.elapsed() * 1000,
        anchor_ids=prepared.anchor_ids,
        target_population=target_population,
        aggregation=aggregation,
        bound_parameters=dict(prepared.environment.parameters),
        trace_table=trace_table,
        query_summary=(
            f"Selection derived from the viewpoint's concept scope: "
            f"{render_query_summary(query, default_derivation_max_hops=registries.derivation_max_hops)}"
            if scope_derived
            else render_query_summary(query, default_derivation_max_hops=registries.derivation_max_hops)
        ),
    )

    deadline.check()

    logger.info(
        "viewpoint execution slug=%s entities=%d/%d connections=%d/%d duration_ms=%.1f",
        slug or "<ad-hoc>",
        result.returned_entity_count,
        result.total_entity_count,
        result.returned_connection_count,
        result.total_connection_count,
        result.duration_ms,
    )
    return result
