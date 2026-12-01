"""Canonical route policy for the document, group and viewpoint authoring surfaces.

A group is identified by the pair (axis, slug) — both are required to name one, so both are
path parameters. Renaming re-files every member, which is a move rather than a field update,
so it keeps an explicit action segment instead of hiding inside ``PATCH``.

A viewpoint is identified by its slug. Its edit contract carries the whole definition, so the
canonical method is ``PUT``; the document edit contract is field-wise optional, so that one is
``PATCH``.
"""

from __future__ import annotations

from src.application.response_contract import CATALOG, EXPORT, ITEM, PAGE, BudgetOverride, ResponseContract
from src.infrastructure.rest.route_policy._types import BODYLESS, MEDIA, TYPED, RouteRow

_ARTIFACT = ("artifact_id",)
_GROUP = ("kind", "slug")
_SLUG = ("slug",)

#: A viewpoint's executed graph, and the styled projection of it, as the GUI draws them whole: bounded
#: by the execution's two configured limits — entities, and the connections between them — which it
#: states with `truncated`, rather than by a page. At the shipped caps (500 entities, 1,000
#: connections) the worst case measured on this repository's own model is ~0.85 MB. A deployment that
#: raises the caps past what the budget holds is told which settings to lower.
_EXECUTED_GRAPH = ResponseContract(
    "item",
    BudgetOverride(
        1024 * 1024,
        "bounded by viewpoints.execution_max_entities and execution_max_connections (500 and 1,000), "
        "which it states with truncated; ~0.85 MB at those caps",
    ),
    remedy=(
        "The answer is bounded by the settings viewpoints.execution_max_entities and "
        "viewpoints.execution_max_connections; lower them, or pass a smaller limit."
    ),
)

DOCUMENT_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/documents", "collection", "documents_list_documents", TYPED,
        cache_directive="no-cache", conditional_read="etag",
        response=PAGE,
    ),
    RouteRow(
        "POST", "/api/documents", "collection", "documents_create_document", TYPED,
        mutation_domain="repository",
    ),
    RouteRow(
        "GET", "/api/documents/{artifact_id}", "detail", "documents_read_document",
        TYPED, identity_parameters=_ARTIFACT, cache_directive="no-cache", conditional_read="etag",
        response=ITEM,
    ),
    RouteRow(
        "PATCH", "/api/documents/{artifact_id}", "detail", "documents_update_document",
        TYPED, identity_parameters=_ARTIFACT, mutation_domain="repository",
    ),
    # The typed tables a document holds: read as rows of values, and edited row by row. No ETag on the
    # read: its body depends on the document type's declaration as well as on the document, and the
    # conditional-read registry is a reviewed set of templates that are functions of the model alone.
    RouteRow(
        "GET", "/api/documents/{artifact_id}/tables", "subresource", "documents_list_document_tables",
        TYPED, identity_parameters=_ARTIFACT, cache_directive="no-cache",
        response=ITEM,
    ),
    RouteRow(
        "PATCH", "/api/documents/{artifact_id}/tables/{table}", "subresource",
        "documents_update_document_table", TYPED,
        identity_parameters=("artifact_id", "table"), mutation_domain="repository",
    ),
    RouteRow(
        # 204: a committed deletion has nothing to say. The dry-run outcome answers 200 with its
        # plan, declared on the route as an alternative rather than folded into this contract.
        "DELETE", "/api/documents/{artifact_id}", "detail", "documents_delete_document",
        BODYLESS, identity_parameters=_ARTIFACT, mutation_domain="repository",
    ),
    RouteRow(
        "GET", "/api/document-types", "catalog", "documents_list_document_types",
        TYPED, cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/document-schemata", "catalog", "documents_read_document_schemata",
        TYPED, cache_directive="no-cache",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/document-types/{doc_type}/free-title", "subresource", "documents_read_free_document_title",
        TYPED, identity_parameters=("doc_type",), cache_directive="no-cache",
        response=ITEM,
    ),
)

GROUP_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/groups", "collection", "groups_list_groups", TYPED,
        cache_directive="no-cache",
        # Four axes of the group registry with each group's counts, not a list of the model's content:
        # it grows with the groups an engagement declares, which an author names one at a time.
        response=CATALOG,
    ),
    RouteRow(
        "POST", "/api/groups", "collection", "groups_create_group", TYPED,
        mutation_domain="repository",
    ),
    RouteRow(
        "PATCH", "/api/groups/{kind}/{slug}", "detail", "groups_update_group", TYPED,
        identity_parameters=_GROUP, mutation_domain="repository",
    ),
    RouteRow(
        "DELETE", "/api/groups/{kind}/{slug}", "detail", "groups_delete_group", TYPED,
        identity_parameters=_GROUP, mutation_domain="repository",
    ),
    RouteRow(
        "POST", "/api/groups/{kind}/{slug}/rename", "operation", "groups_rename_group",
        TYPED, identity_parameters=_GROUP, mutation_domain="repository",
    ),
    RouteRow(
        "POST", "/api/groups/{kind}/{slug}/archive", "operation", "groups_archive_group",
        TYPED, identity_parameters=_GROUP, mutation_domain="repository",
    ),
    RouteRow(
        "POST", "/api/groups/{kind}/{slug}/unarchive", "operation", "groups_unarchive_group",
        TYPED, identity_parameters=_GROUP, mutation_domain="repository",
    ),
)

VIEWPOINT_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/viewpoints", "collection", "viewpoints_list_viewpoints",
        TYPED, cache_directive="no-cache",
        response=CATALOG,
    ),
    RouteRow(
        "POST", "/api/viewpoints", "collection", "viewpoints_create_viewpoint",
        TYPED, mutation_domain="repository",
    ),
    RouteRow(
        "PUT", "/api/viewpoints/{slug}", "detail", "viewpoints_replace_viewpoint",
        TYPED, identity_parameters=_SLUG, mutation_domain="repository",
    ),
    RouteRow(
        # 204 like every other committed deletion. Its dry run answers 200 with the persist
        # envelope, and a deletion refused because diagrams still pin the slug answers 409
        # ``viewpoint_referenced`` — a refusal is an error, not a success carrying ``ok: false``.
        "DELETE", "/api/viewpoints/{slug}", "detail", "viewpoints_delete_viewpoint",
        BODYLESS, identity_parameters=_SLUG, mutation_domain="repository",
    ),
    RouteRow(
        "GET", "/api/viewpoints/{slug}/referencers", "subresource",
        "viewpoints_list_viewpoint_referencers", TYPED,
        identity_parameters=_SLUG, cache_directive="no-cache",
        response=PAGE,
    ),
    RouteRow(
        "GET", "/api/viewpoints/pins", "singleton", "viewpoints_read_viewpoint_pins",
        TYPED, cache_directive="no-cache",
        response=ITEM,
    ),
    RouteRow(
        "PUT", "/api/viewpoints/pins", "singleton", "viewpoints_replace_viewpoint_pins",
        TYPED, mutation_domain="repository",
    ),
    RouteRow(
        "GET", "/api/viewpoints/criteria-catalog", "catalog", "viewpoints_read_criteria_catalog",
        TYPED, cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "POST", "/api/viewpoints/execute", "operation", "viewpoints_execute_viewpoint",
        TYPED, timeout_class="derived-graph",
        # One execution's graph, bounded by its entity limit and stating its total and returned counts
        # and whether it was truncated: a cursor over entities would split its connections across pages.
        response=_EXECUTED_GRAPH,
    ),
    RouteRow(
        "POST", "/api/viewpoints/execute-diagram", "operation", "viewpoints_execute_viewpoint_diagram",
        TYPED, timeout_class="derived-graph",
        response=_EXECUTED_GRAPH,
    ),
    RouteRow(
        "POST", "/api/viewpoints/execute-projection", "operation",
        "viewpoints_execute_viewpoint_projection", TYPED,
        timeout_class="derived-graph",
        response=_EXECUTED_GRAPH,
    ),
    RouteRow(
        "POST", "/api/viewpoints/export-csv", "operation", "viewpoints_export_viewpoint_csv", MEDIA,
        timeout_class="derived-graph",
        response=EXPORT,
    ),
    RouteRow(
        "POST", "/api/viewpoints/export-render", "operation", "viewpoints_export_viewpoint_render", MEDIA,
        timeout_class="derived-graph",
        response=EXPORT,
    ),
    RouteRow(
        "POST", "/api/viewpoints/summarize", "operation", "viewpoints_summarize_viewpoint",
        TYPED, timeout_class="derived-graph",
        response=ITEM,
    ),
)
