"""MCP read tool for listing and executing viewpoint definitions."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Literal, cast

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.response_contract import Detail
from src.application.response_shaping import EVERY_ROW, hoisted_page_body, project
from src.application.verification._issue_serialization import told_answer
from src.application.viewpoints.evaluate_viewpoint import (
    UnknownViewpointSlugError,
    ViewpointExecutionRequest,
    ViewpointExecutionTimeoutError,
    evaluate_viewpoint,
)
from src.application.viewpoints.execution_result import ViewpointExecutionResult
from src.application.viewpoints.listing import list_viewpoints
from src.application.viewpoints.parameter_binding import ViewpointParameterError
from src.application.viewpoints.pins import load_pinned_slugs
from src.application.viewpoints.result_summaries import ordered_witness_chain
from src.config.viewpoints_settings import (
    viewpoints_derivation_max_hops,
    viewpoints_execution_default_connection_limit_mcp,
    viewpoints_execution_default_entity_limit_mcp,
    viewpoints_execution_max_connections,
    viewpoints_execution_max_entities,
    viewpoints_execution_timeout_seconds,
    viewpoints_legibility_budget,
)
from src.domain.paging import Page
from src.domain.purpose_lines import entry_as_written
from src.domain.relationships.relationship_reachability import DerivationLimitError
from src.domain.viewpoints.viewpoint_binding_evaluation import BindingCardinalityError
from src.domain.viewpoints.viewpoint_lineage import fork_status
from src.domain.viewpoints.viewpoint_query_parsing import query_from_mapping
from src.domain.viewpoints.viewpoint_scope_query import definition_with_scope_query
from src.domain.viewpoints.viewpoint_summary import render_query_summary
from src.domain.viewpoints.viewpoints import ViewpointCatalog, ViewpointDefinition
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.assurance.signal_attribute_capability import (
    composed_signal_attribute_capability,
)
from src.infrastructure.mcp import execution_failure as failures
from src.infrastructure.mcp.artifact_mcp.context import (
    RepoScope,
    repo_cached,
    resolve_repo_root,
    resolve_repo_roots,
    roots_key,
)
from src.infrastructure.mcp.tool_annotations import READ_ONLY
from src.infrastructure.viewpoint_declarations import load_effective_viewpoint_catalog
from src.infrastructure.viewpoints_snapshot import configured_registry_snapshot
from src.infrastructure.write.artifact_write.viewpoint_type_guidance import summarize_scope

#: What a listing row names a viewpoint by: enough to choose one and to know what executing it takes.
#: The rest — its description, the plain-language query summary and scope — is
#: the definition's, read with action='read'. Listed whole, the catalogue was ~80 KB as sent.
_LISTED = (
    "slug", "version", "name", "role", "purpose", "stakeholders", "concerns", "parameters", "pinned", "forked_from",
    "fork_status",
)


def _viewpoint_entry(
    definition: ViewpointDefinition, *, pinned_slugs: frozenset[str], merged: ViewpointCatalog
) -> dict[str, object]:
    # The entry must describe the ACTIVE selection: a scope-mode definition's
    # (possibly divergent) inactive query never appears as its summary.
    active_query = definition_with_scope_query(definition)[0].query
    return {
        "slug": definition.slug,
        "version": definition.version,
        "name": definition.name,
        "role": definition.role,
        "description": definition.description,
        "purpose": list(definition.purpose),
        "content": list(definition.content),
        "stakeholders": [entry_as_written(entry) for entry in definition.stakeholders],
        "concerns": [entry_as_written(entry) for entry in definition.concerns],
        "representation_types": list(definition.representation_types),
        "scope_summary": summarize_scope(definition.scope),
        "query_summary": (
            render_query_summary(active_query, default_derivation_max_hops=viewpoints_derivation_max_hops())
            if active_query is not None
            else None
        ),
        "parameters": [
            {"name": parameter.name, "type": parameter.value_type, "required": parameter.required}
            for parameter in (() if definition.query is None else definition.query.parameters)
        ],
        "pinned": definition.slug in pinned_slugs,
        "forked_from": (
            {
                "slug": definition.forked_from.slug,
                "version": definition.forked_from.version,
            }
            if definition.forked_from is not None
            else None
        ),
        # Staleness by content-digest comparison against the CURRENT origin, never by
        # version comparison — versions are hand-edited integers.
        "fork_status": fork_status(
            definition.forked_from,
            merged.get(definition.forked_from.slug) if definition.forked_from is not None else None,
        ),
    }


#: What a summary execution says in place of the aggregation it leaves out.
AGGREGATION_OMITTED = "omitted; detail='full' includes it"


def _at_detail(result: dict[str, object], detail: Detail) -> dict[str, object]:
    """An execution at the detail asked for: the summary states the aggregation's absence rather than
    carrying the overview a graph surface opens with — every aggregate pair of a dense population."""
    if detail == "full" or result.get("aggregation") is None:
        return result
    return {**result, "aggregation": AGGREGATION_OMITTED}


def _execution_answer(
    result: ViewpointExecutionResult, detail: Detail, fields: list[str] | None, roots: Sequence[Path],
) -> dict[str, object]:
    answer = _at_detail(told_answer(result, roots), detail)
    selected = ["id", *fields] if fields else None
    keep = frozenset(selected or ("id",))
    every_row: dict[str, object] = {}
    for key, total in (("entities", result.total_entity_count), ("connections", result.total_connection_count)):
        records = cast(tuple[Mapping[str, object], ...], answer[key])
        rows = tuple(project(record, selected) for record in records)
        body = hoisted_page_body(Page(rows, None, total), rows, keep=keep)
        answer[key] = body["items"]
        if EVERY_ROW in body:
            every_row[key] = body[EVERY_ROW]
    return {**answer, EVERY_ROW: every_row} if every_row else answer


def register_query_viewpoint_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        name="artifact_query_viewpoint",
        title="Artifact Query: Viewpoints",
        description=(
            "List or read viewpoint definitions, or execute a viewpoint with optional fields and shared row values. "
            "action='list': browse the effective merged viewpoint catalog — per viewpoint its "
            "slug, version, name, role, purpose, stakeholders, concerns, parameters, whether it is pinned "
            "(engagement-local quick access) and, for a fork, its origin and whether it is stale. "
            "role 'question' means executing it answers something a reader asks; 'diagram-scope' means it "
            "states which elements a diagram of its kind may show, and executed it returns every element of "
            "those types. Questions are listed first. "
            "Pass stakeholder to match a stakeholder's full label (case-insensitive) or artifact id. "
            "action='read' (slug=...): one viewpoint whole — description, content, stakeholders, "
            "concerns, representation types, a scope summary and a plain-language query_summary, "
            "so you see what it means before executing it. "
            "action='execute': run a definition's query (slug=...) or an ad-hoc query "
            "(query=..., in the viewpoint-definition schema — see artifact_help's 'viewpoints' "
            "topic for the grammar); returns entity and connection summaries — at most limit "
            "entities, and of the connections between them at most connection_limit, modelled "
            "before derived — with the four counts, entity_limit, connection_limit and truncated, "
            "matrix_axes (criteria-axes matrix only), warnings, and the echoed query_summary. A "
            "derived connection names its witnesses in via_connection_ids; read its ordered chain "
            "with artifact_query_witness_chain. No presentation/styling/column parameters exist here. "
            "A field every row in a list has alike is stated once in every_row.entities or "
            "every_row.connections instead of on each row. Pass fields=[...] to project only the "
            "keys you need in both lists. Each row keeps its id and any field you request that it carries. "
            "limit (entities) and connection_limit (execute only) default small to fit an answer to "
            "your context — the settings viewpoints.execution_default_entity_limit_mcp and "
            "execution_default_connection_limit_mcp — and are capped by the hard limits. "
            "detail='summary' (default) leaves out the aggregation overview a graph surface opens "
            "with, and says so; detail='full' includes it."
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_viewpoint(
        action: Literal["list", "read", "execute"],
        slug: str | None = None,
        query: dict[str, object] | None = None,
        limit: int | None = None,
        connection_limit: int | None = None,
        detail: Detail = "summary",
        parameters: dict[str, object] | None = None,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
        fields: list[str] | None = None,
        stakeholder: str | None = None,
    ) -> dict[str, object]:
        if stakeholder is not None and action != "list":
            raise ValueError("stakeholder is only accepted with action='list'")
        roots = resolve_repo_roots(repo_scope=repo_scope, repo_root=repo_root, repo_preset=None, enterprise_root=None)
        merged_catalog = load_effective_viewpoint_catalog(roots)

        if action in ("list", "read"):
            engagement_root = resolve_repo_root(repo_root=repo_root, repo_preset=None)
            known_slugs = frozenset(d.slug for d in merged_catalog.entries)
            pinned_slugs = frozenset(load_pinned_slugs(engagement_root, known_slugs=known_slugs).slugs)
            if action == "read":
                definition = merged_catalog.get(slug) if slug is not None else None
                if definition is None:
                    raise ValueError(f"action='read' takes the slug of a viewpoint in the catalog, not {slug!r}")
                return {"viewpoint": _viewpoint_entry(definition, pinned_slugs=pinned_slugs, merged=merged_catalog)}
            entries = [
                project(_viewpoint_entry(d, pinned_slugs=pinned_slugs, merged=merged_catalog), _LISTED)
                for d in list_viewpoints(merged_catalog, stakeholder=stakeholder)
            ]
            return {"viewpoints": entries}

        if (slug is None) == (query is None):
            raise ValueError("action='execute' requires exactly one of 'slug' or 'query'")
        parsed_query = query_from_mapping(query, label="query") if query is not None else None
        request = ViewpointExecutionRequest(
            slug=slug, query=parsed_query, limit=limit, parameters=parameters, connection_limit=connection_limit,
        )

        catalogs = process_runtime_catalogs()
        repo = repo_cached(roots_key(roots))
        registries = configured_registry_snapshot(catalogs, repo.repo_roots)
        try:
            result = evaluate_viewpoint(
                request,
                catalog=merged_catalog,
                read_access=repo,
                registries=registries,
                index_generation=repo.read_model_version().generation,
                max_entities=viewpoints_execution_max_entities(),
                default_limit=viewpoints_execution_default_entity_limit_mcp(),
                default_legibility_budget=viewpoints_legibility_budget(),
                timeout_seconds=viewpoints_execution_timeout_seconds(),
                max_connections=viewpoints_execution_max_connections(),
                default_connection_limit=viewpoints_execution_default_connection_limit_mcp(),
                signal_capability=composed_signal_attribute_capability(),
            )
        except UnknownViewpointSlugError as exc:
            raise ValueError(str(exc)) from exc
        # MCP answers in-band — `{"error": {code, path, message}}`, no HTTP envelope — but with the
        # SAME codes REST returns. See `mcp.execution_failure`.
        except ViewpointParameterError as exc:
            return failures.rejected_parameter(exc)
        except BindingCardinalityError as exc:
            return failures.binding_cardinality(exc)
        except DerivationLimitError as exc:
            return failures.traversal_budget_exceeded(str(exc))
        except ViewpointExecutionTimeoutError as exc:
            return failures.traversal_budget_exceeded(str(exc))
        return _execution_answer(result, detail, fields, roots)

    @mcp.tool(
        name="artifact_query_witness_chain",
        title="Artifact Query: Witness Chain",
        description=(
            "The witness chain of one derived connection from a viewpoint execution, as an ordered "
            "source-to-target walk of the modelled connections it rests on: each step's "
            "connection_id, connection_type, source, target, hop_index and direction (forward, or "
            "reverse where the walk runs against the authored order). Pass the derived connection's "
            "source, target and via_connection_ids as the execution answered them. complete is false, "
            "with no steps, when a witness was deleted since the derivation."
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_witness_chain(
        source: str,
        target: str,
        via_connection_ids: list[str],
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
    ) -> dict[str, object]:
        roots = resolve_repo_roots(repo_scope=repo_scope, repo_root=repo_root, repo_preset=None, enterprise_root=None)
        steps = ordered_witness_chain(source, target, via_connection_ids, repo_cached(roots_key(roots)))
        return {"complete": bool(steps), "steps": [asdict(step) for step in steps]}
