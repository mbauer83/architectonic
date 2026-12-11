"""Canonical route policy for the diagram, matrix and diagram-type surfaces.

A matrix is a diagram of the matrix kind, but it is created and replaced through its own
request contract, so ``/api/matrices`` is the collection those operations address; reads that
do not care about the kind stay on ``/api/diagrams``.

Diagram writes and renders are ``derived-graph``: they run PlantUML or a model traversal, and
the generic client timeout is not a promise this surface can keep.
"""

from __future__ import annotations

from src.application.response_contract import CATALOG, EXPORT, ITEM, PAGE, BudgetOverride, ResponseContract
from src.infrastructure.rest.route_policy._types import MEDIA, TYPED, RouteRow

_ID = ("artifact_id",)

#: The picture an editor arranges states every element and relation with the drawing an editor paints it
#: with, so it is sized by the diagram and read whole: 4 to 5 KB an element and ~1.5 KB a relation as sent, and
#: a diagram of forty-odd elements was past the house budget of an item, which closed the editor on it.
#: MCP reads the same arrangement without the drawings, a page at a time (`artifact_query_diagram_layout`).
_EDITORS_PICTURE = ResponseContract("item", BudgetOverride(
    1024 * 1024,
    "an editor paints the picture whole, with each element's drawing: 4 to 5 KB an element, ~1.5 KB a relation",
))

DIAGRAM_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/diagrams", "collection", "diagrams_list_diagrams", TYPED,
        cache_directive="no-cache", conditional_read="etag",
        response=PAGE,
    ),
    RouteRow(
        "POST", "/api/diagrams", "collection", "diagrams_create_diagram", TYPED,
        mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}", "detail", "diagrams_read_diagram", TYPED,
        identity_parameters=_ID, cache_directive="no-cache", conditional_read="etag",
        response=ITEM,
    ),
    RouteRow(
        "PUT", "/api/diagrams/{artifact_id}", "detail", "diagrams_replace_diagram", TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    # A delta over the stored diagram — parts, members, bindings, layout — where the PUT states it whole. It draws
    # the diagram again, hence `derived-graph`.
    RouteRow(
        "PATCH", "/api/diagrams/{artifact_id}", "detail", "diagrams_patch_diagram", TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "DELETE", "/api/diagrams/{artifact_id}", "detail", "diagrams_delete_diagram", TYPED,
        identity_parameters=_ID, mutation_domain="repository",
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/entities", "subresource", "diagrams_list_diagram_entities",
        TYPED,
        identity_parameters=_ID, cache_directive="no-cache", conditional_read="etag",
        response=PAGE,
    ),
    # A construct the diagram owns, at the diagram's own address. Two segments for the two parts of
    # its composite identifier (`{diagram}#{entity_type}/{local_id}`), because a slash inside a single
    # path parameter ends the segment — and an encoded one is decoded back before routing, so the flat
    # entity address cannot carry these at all. Sub-entities of the diagram, addressed as such.
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/entities/{entity_type}/{local_id}", "detail",
        "diagrams_read_diagram_entity", TYPED,
        identity_parameters=("artifact_id", "entity_type", "local_id"),
        # No ETag: the conditional-read registry is a reviewed set of model-derived templates, and
        # claiming eligibility without being in it would be a promise the middleware does not keep.
        # Worth adding deliberately later; not worth claiming now.
        cache_directive="no-cache", conditional_read="none",
        response=ITEM,
    ),
    # The neighbourhood of such a construct, at the same address: the entity neighbourhood's reading,
    # which the flat `/api/entities/{artifact_id}/neighbors` cannot reach for the slash in its id.
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/entities/{entity_type}/{local_id}/neighbors", "subresource",
        "diagrams_read_diagram_entity_neighbors", TYPED,
        identity_parameters=("artifact_id", "entity_type", "local_id"),
        cache_directive="no-cache", conditional_read="none", timeout_class="derived-graph",
        response=ITEM,
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/connections", "subresource", "diagrams_list_diagram_connections",
        TYPED, identity_parameters=_ID, cache_directive="no-cache",
        response=PAGE,
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/context", "subresource", "diagrams_read_diagram_context",
        TYPED, identity_parameters=_ID, cache_directive="no-cache",
        # Every element and relation one diagram draws, with what the editor shows of each: sized by
        # the diagram, not the model — ~290 KB for the largest diagram of this repository's own model.
        response=ResponseContract("item", BudgetOverride(
            1024 * 1024, "a diagram's context carries every element it draws; the largest here is ~290 KB",
        )),
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/svg", "subresource", "diagrams_read_diagram_svg", MEDIA,
        identity_parameters=_ID, cache_directive="no-cache", timeout_class="derived-graph",
        response=EXPORT,
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/download", "subresource", "diagrams_download_diagram_source",
        MEDIA, identity_parameters=_ID, timeout_class="derived-graph",
        response=EXPORT,
    ),
    # The diagram as one HTML file that reads without a backend. A read, recorded by name in the decision
    # log rather than counted (the operation is `recorded`): the file leaves every control. `no-store`: each
    # answer is an export of its own, stamped with the time it was made.
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/portable", "subresource", "diagrams_export_portable_diagram", MEDIA,
        identity_parameters=_ID, cache_directive="no-store", timeout_class="derived-graph",
        response=EXPORT,
    ),
    # What a reader can do with the attributes of the entities this diagram draws: the types and
    # specializations occurring on it, and per type the attributes, what each is declared to be, which
    # can take a colour, and how many drawn entities carry a value.
    #
    # Owned by the viewpoints router, following `viewpoints_read_diagram_viewpoint_projection`: it
    # answers a *styling* question at the diagram's address, and the styling machinery is the
    # viewpoints'. `derived-graph` because it resolves each drawn entity's effective attribute schema,
    # which is per (type, specialization) rather than per diagram. `no-cache` and no conditional read:
    # the conditional-read registry is a reviewed set of model-derived templates, and claiming
    # eligibility without being in it promises something the middleware does not keep.
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/attribute-panel", "subresource",
        "viewpoints_read_diagram_attribute_panel", TYPED,
        identity_parameters=_ID, cache_directive="no-cache", timeout_class="derived-graph",
        response=ITEM,
    ),
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/viewpoint-projection", "subresource",
        "viewpoints_read_diagram_viewpoint_projection", TYPED,
        identity_parameters=_ID, cache_directive="no-cache", timeout_class="derived-graph",
        response=ITEM,
    ),
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/sync", "operation", "diagrams_sync_diagram_to_model",
        TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "PATCH", "/api/diagrams/{artifact_id}/entities/{classifier_id}/metadata", "subresource",
        "diagrams_update_diagram_classifier_metadata", TYPED,
        identity_parameters=("artifact_id", "classifier_id"), mutation_domain="repository",
    ),
    RouteRow(
        "PATCH", "/api/diagrams/{artifact_id}/entities/{classifier_id}/attributes/{attribute_id}/metadata",
        "subresource", "diagrams_update_diagram_attribute_metadata", TYPED,
        identity_parameters=("artifact_id", "classifier_id", "attribute_id"),
        mutation_domain="repository",
    ),
    RouteRow(
        "PUT", "/api/diagrams/{artifact_id}/edges/{edge_key}/label", "subresource",
        "diagrams_set_diagram_edge_label", TYPED,
        identity_parameters=("artifact_id", "edge_key"), mutation_domain="repository",
    ),
    # Arranging a diagram: the picture an editor arranges (PlantUML's, read, with the stored layout),
    # resized shapes drawn by the composer, and a patch of the layout block. The read and the drawing
    # run PlantUML or the composer, hence `derived-graph`; the patch may take a first layout over from
    # PlantUML's picture, which renders it.
    RouteRow(
        "GET", "/api/diagrams/{artifact_id}/layout/geometry", "subresource",
        "diagrams_read_diagram_layout_geometry", TYPED,
        identity_parameters=_ID, cache_directive="no-store", timeout_class="derived-graph",
        response=_EDITORS_PICTURE,
    ),
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/layout/geometry/preview", "operation",
        "diagrams_preview_diagram_layout_geometry", TYPED,
        identity_parameters=_ID, cache_directive="no-store", timeout_class="derived-graph",
        response=_EDITORS_PICTURE,
    ),
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/layout/preview", "operation",
        "diagrams_preview_diagram_layout_shapes", TYPED,
        identity_parameters=_ID, cache_directive="no-store", timeout_class="derived-graph",
        response=ITEM,
    ),
    # A canvas session's picture: the stored diagram with its unsaved part commands applied as Save applies them,
    # drawn by PlantUML, hence `derived-graph`. Writes nothing.
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/parts/preview", "operation",
        "diagrams_preview_diagram_parts", TYPED,
        identity_parameters=_ID, cache_directive="no-store", timeout_class="derived-graph",

        response=ITEM,
    ),
    # Where the title and the legend of a diagram being arranged go: the composer's rule over the numbers the
    # editor sends, no picture drawn, hence the default budget.
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/layout/surround/preview", "operation",
        "diagrams_preview_diagram_surround", TYPED,
        identity_parameters=_ID, cache_directive="no-store",
        response=ITEM,
    ),
    RouteRow(
        "PATCH", "/api/diagrams/{artifact_id}/layout", "subresource", "diagrams_patch_diagram_layout", TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "POST", "/api/diagrams/{artifact_id}/layout/arrange", "operation", "diagrams_arrange_diagram_layout", TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "POST", "/api/diagrams/preview", "operation", "diagrams_preview_diagram", TYPED,
        timeout_class="derived-graph",
        response=ITEM,
    ),
    RouteRow(
        "GET", "/api/diagram-entity-discovery", "collection", "diagrams_discover_diagram_entities",
        TYPED, cache_directive="no-cache", timeout_class="derived-graph",
        response=PAGE,
    ),
    RouteRow(
        "GET", "/api/diagram-refs", "collection", "diagrams_list_diagram_references",
        TYPED, cache_directive="no-cache",
        response=PAGE,
    ),
    RouteRow(
        "GET", "/api/diagram-images/{filename}", "detail", "diagrams_read_diagram_image", MEDIA,
        identity_parameters=("filename",), cache_directive="no-cache", timeout_class="derived-graph",
        response=EXPORT,
    ),
)

MATRIX_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "POST", "/api/matrices", "collection", "matrices_create_matrix", TYPED,
        mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "PUT", "/api/matrices/{artifact_id}", "detail", "matrices_replace_matrix", TYPED,
        identity_parameters=_ID, mutation_domain="repository", timeout_class="derived-graph",
    ),
    RouteRow(
        "GET", "/api/matrices/{artifact_id}/config", "subresource", "matrices_read_matrix_config",
        TYPED, identity_parameters=_ID, cache_directive="no-cache",
        response=ITEM,
    ),
    RouteRow(
        "POST", "/api/matrices/preview", "operation", "matrices_preview_matrix", TYPED,
        timeout_class="derived-graph",
        response=ITEM,
    ),
)

DIAGRAM_TYPE_ROWS: tuple[RouteRow, ...] = (
    RouteRow(
        "GET", "/api/diagram-types", "catalog", "diagrams_list_diagram_types", TYPED,
        cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/diagram-types/{diagram_type}/ui-config", "subresource",
        "diagrams_read_diagram_type_ui_config", TYPED,
        identity_parameters=("diagram_type",), cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/diagram-types/{diagram_type}/structure", "subresource",
        "diagrams_read_diagram_type_structure", TYPED,
        identity_parameters=("diagram_type",), cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/diagram-types/{diagram_type}/entity-types", "subresource",
        "diagrams_list_diagram_type_entity_types", TYPED,
        identity_parameters=("diagram_type",), cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/diagram-types/{diagram_type}/connection-types", "subresource",
        "diagrams_list_diagram_type_connection_types", TYPED,
        identity_parameters=("diagram_type",), cache_directive="private",
        response=CATALOG,
    ),
    RouteRow(
        "GET", "/api/diagram-types/datatype/types", "collection", "diagrams_list_datatype_types",
        TYPED, cache_directive="no-cache",
        response=PAGE,
    ),
    RouteRow(
        "GET", "/api/diagram-types/datatype/types/{type_id}/usages", "subresource",
        "diagrams_list_datatype_type_usages", TYPED,
        identity_parameters=("type_id",), cache_directive="no-cache",
        response=PAGE,
    ),
)
