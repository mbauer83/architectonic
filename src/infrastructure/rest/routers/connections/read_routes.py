"""Read-only connection routes registered by the main connections router."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from src.application.artifact_order import by_artifact_id
from src.application.artifacts.keyword_search import keyword_search_page
from src.application.entity_type_predicates import is_internal_entity_type
from src.application.modeling.enterprise_reference import (
    GLOBAL_ARTIFACT_ENTITY_TYPE,
    proxies_an_entity,
)
from src.application.modeling.proposal_standing import standing_subject
from src.application.modeling.relationship_check import relationship_checks
from src.application.modeling.relationship_refusal import pair_derivation
from src.application.ontology_views import (
    classification_levels_payload,
    element_appearance_payload,
)
from src.application.response_shaping import page_body
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.paging import page_in_order
from src.domain.search_records import RecordType, SearchableKind
from src.infrastructure.candidates.search import candidate_search_records
from src.infrastructure.relationship_check_wire import asked
from src.infrastructure.rendering.diagram_selection import connections_among
from src.infrastructure.rest.contracts.authoring_catalogs import (
    ClassificationLevelsResponse,
    ElementAppearanceResponse,
    OntologyClassificationResponse,
    OntologyPairResponse,
    RelationNotationsResponse,
    RelationshipChecksRequest,
    RelationshipChecksResponse,
)
from src.infrastructure.rest.contracts.connections import ConnectionListResponse, ConnectionsAmongRequest
from src.infrastructure.rest.contracts.errors import ApiError, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.search import KeywordSearchResponse
from src.infrastructure.rest.contracts.write_help import WriteHelpResponse
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._global_search import (
    prioritize_global_hits,
    visible_diagram_entity_types,
)
from src.infrastructure.rest.routers._openapi import (
    TAG_CONNECTIONS,
    TAG_ENTITIES,
    TAG_TAXONOMY,
)
from src.infrastructure.rest.routers._paging import KeywordSearchPageQuery, PageQuery
from src.infrastructure.rest.routers._search_hits import search_hit_to_dict


def register_connection_read_routes(router: APIRouter) -> None:
    """Attach read endpoints while keeping the write router within the file-size limit."""

    @router.get("/api/connections", tags=[TAG_CONNECTIONS], summary="List connections (AND-filtered)",
        response_model=ConnectionListResponse)
    def get_connections(
        entity_id: str,
        page: PageQuery,
        direction: Literal["any", "outbound", "inbound"] = "any",
        conn_type: str | None = None,
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """One page of the connections touching `entity_id`, by artifact id. `conn_type` filters by connection type."""
        conns = s.get_repo().find_connections_for(entity_id, direction=direction, conn_type=conn_type)
        cut = page_in_order(conns, key=by_artifact_id, request=page)
        standing_of = catalogs.connections.relationship_standing
        return {**page_body(cut), "items": [s.connection_to_dict(c, standing_of) for c in cut.items]}

    @router.post("/api/connections/among", tags=[TAG_CONNECTIONS],
        summary="Connections with both endpoints in a set of entities",
        response_model=ConnectionListResponse)
    def get_connections_among(
        body: ConnectionsAmongRequest, catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """The model's connections among these entities — the induced subgraph over the set.

        What a picture of a set of elements draws without being told: a connection with one
        endpoint outside the set has nothing to attach to. Served as one read rather than as a
        star per node, because a caller assembling it from stars gets an answer that depends on
        which nodes it happened to ask about — an edge between two of them is incident to neither
        of the ones it asked for, so it is never in any response and nothing filters it out.

        The same invariant a viewpoint's population already states, and the same rule a diagram's
        membership already resolves; this exposes it once rather than adding a third reading.

        The caller supplies the entity IDs as an array. Results are paged by artifact id.
        """
        wanted = [identifier for entity_id in body.entity_ids if (identifier := entity_id.strip())]
        repo = s.get_repo()
        found = [
            connection
            for connection_id in connections_among(repo, wanted)
            if (connection := repo.get_connection(connection_id)) is not None
        ]
        cut = page_in_order(found, key=by_artifact_id, request=body.page_request())
        standing_of = catalogs.connections.relationship_standing
        return {**page_body(cut), "items": [s.connection_to_dict(c, standing_of) for c in cut.items]}

    @router.get("/api/search", tags=[TAG_ENTITIES], summary="Keyword search over artifacts",
        response_model=KeywordSearchResponse)
    def search(
        q: str,
        page: KeywordSearchPageQuery,
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
        domain: Annotated[list[str] | None, Query(
            description="Match entities in these domains, case-insensitively.",
        )] = None,
        artifact_type: Annotated[list[str] | None, Query(
            description=(
                "Match entities, connections, diagrams and documents with these types, as the artifact listing does. "
                "A connection's type is its conn_type. A diagram's type is its diagram_type, and 'diagram' names "
                "every diagram. A document's type is its doc_type. Scratchpads, their notes and candidate "
                "architectures have no type, so naming one leaves them out."
            ),
        )] = None,
        include_record_types: Annotated[list[SearchableKind] | None, Query(
            description="Kinds to search, including candidate architectures. The default excludes connections.",
        )] = None,
        prefer_record_type: Annotated[RecordType | None, Query(description="Record type to prefer in ranking.")] = None,
        strict_record_type: Annotated[bool, Query(description="Restrict results to the preferred type.")] = False,
    ) -> dict[str, Any]:
        """One page of the ranking, cut by rank: a relevance order has no key of its own, so the cursor
        names the last rank served and the next page asks the use case for the ranking that deep."""
        query, cut = keyword_search_page(
            s.get_repo(), q, page=page, domain=domain, artifact_type=artifact_type,
            include_record_types=include_record_types, prefer_record_type=prefer_record_type,
            strict_record_type=strict_record_type,
            candidate_source=lambda: candidate_search_records(s.maybe_engagement_root()),
            visible_diagram_entity_types=visible_diagram_entity_types(catalogs),
            order_hits=prioritize_global_hits,
        )
        standing_of = s.baseline_standing_reader()
        return {
            "query": query,
            **page_body(cut),
            "items": [
                search_hit_to_dict(hit, standing=standing_of(standing_subject(hit.record)))
                for hit in cut.items
            ],
        }

    @router.get("/api/relation-notations", tags=[TAG_CONNECTIONS],
        summary="How each relationship type is drawn", response_model=RelationNotationsResponse)
    def get_relation_notations(
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """Line style and end markers per connection type, from the ontology.

        Served whole: a graph surface styles hundreds of edges spanning every relationship type
        it happens to meet, and a request per type would be a request per edge in the worst
        case. The shapes are structural ("hollow triangle at the target"), never named after the
        relationship, so a renderer can honour them without knowing this ontology's vocabulary.
        """
        return {"notations": catalogs.connections.all_relation_notations()}

    @router.get("/api/ontology/classification-levels", tags=[TAG_TAXONOMY],
        summary="How the meta-ontology classifies elements and relationships",
        response_model=ClassificationLevelsResponse)
    def get_classification_levels(
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """The classification ladder, as data.

        Its own address because `/api/ontology/classification` is taken and means something else —
        what one entity type may connect to. The two are different questions and a shared address
        answering both by which parameter arrived is the mistake that split it.

        Every level crosses as `{id, label, source, …}` with an **opaque string id**: a generated
        union over this meta-ontology's ids would bake its chain into the frontend contract, and a
        second meta-ontology declaring its own would fail to typecheck instead of reshaping the
        view. Resolved through `classification_levels_for`, so the answer is whichever module
        governs, never a constant assembled once.
        """
        return classification_levels_payload(catalogs.ontology)

    @router.get("/api/ontology/element-appearance", tags=[TAG_TAXONOMY],
        summary="How elements are drawn — colour per domain, corners per type",
        response_model=ElementAppearanceResponse)
    def get_element_appearance(
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """What the ontology declares about drawing its elements, resolved for a client.

        Corners arrive per entity *type* rather than per class: the classes are the ontology's own
        vocabulary and resolving them is its business, so a renderer receives `square`, `rounded`
        or `diagonal` and honours it without knowing what a `motivation-element` is.

        Served at all because this was three hardcoded palettes disagreeing on every domain, one of
        them missing a domain entirely.
        """
        return element_appearance_payload(catalogs.ontology)

    @router.get("/api/ontology/classification", tags=[TAG_CONNECTIONS],
        summary="What one entity type may connect to", response_model=OntologyClassificationResponse)
    def get_ontology_classification(
        source_type: str,
        source_id: str | None = None,
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        # Split from `/api/ontology/pairs`. One address used to answer both questions, choosing its
        # response shape by whether `target_type` was supplied, so no schema could describe it — and an
        # invalid endpoint came back as a 200 carrying an `error` string, a whole-operation failure
        # wearing a success code. That rationale lives here rather than in the docstring because
        # FastAPI serves the docstring as the OpenAPI `description`, where it described a parameter
        # this operation does not have and left readers of /docs looking for `target_type`.
        """Every relationship available from this entity type, grouped by direction.

        For what may be drawn between an ordered *pair* of types, use `/api/ontology/pairs`.

        `source_id` is optional and does not narrow the answer — it corrects what the answer is about.
        Given the id of a global-artifact reference, the governing type is the type of the entity it
        *references* rather than the internal proxy type `source_type` names, and a caller cannot know
        that without asking. Naming a document or diagram reference is refused (422) rather than
        answered about the wrong type.
        """
        source, source_invalid = _resolve_effective_type(source_id, source_type, catalogs)
        if source_invalid:
            raise _not_a_connection_endpoint("source_id")
        return {"source_type": source_type, **catalogs.connections.classify_connections(source)}

    @router.get("/api/ontology/pairs", tags=[TAG_CONNECTIONS],
        summary="Relationship types permitted between two entity types",
        response_model=OntologyPairResponse)
    def get_ontology_pair(
        source_type: str,
        target_type: str,
        source_id: str | None = None,
        target_id: str | None = None,
        catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        # `target_type` is required here, which is the point of the split: it is not a filter that
        # narrows the classification, it selects a different question with a different answer.
        """What may be drawn between this ordered pair of entity types.

        For everything reachable from a single type, use `/api/ontology/classification`.

        `source_id` and `target_id` are optional and resolve global-artifact references to the type of
        the entity referenced, as on the classification read; either naming a document or diagram
        reference is refused (422).
        """
        source, source_invalid = _resolve_effective_type(source_id, source_type, catalogs)
        target, target_invalid = _resolve_effective_type(target_id, target_type, catalogs)
        if source_invalid:
            raise _not_a_connection_endpoint("source_id")
        if target_invalid:
            raise _not_a_connection_endpoint("target_id")
        connection_types = catalogs.connections.permissible_connection_types(source, target)
        return {
            "source_type": source_type,
            "target_type": target_type,
            "connection_types": list(connection_types),
            "symmetric": [item for item in connection_types if catalogs.connections.is_symmetric(item)],
            "relationship_kind_map": {
                item: catalogs.connections.relationship_kind(item) for item in connection_types
            },
            "derivation": pair_derivation(
                catalogs.connections, catalogs.ontology.all_connection_type_names(), source, target
            ),
        }

    @router.post("/api/ontology/relationship-checks", tags=[TAG_CONNECTIONS],
        summary="Where each of a list of relationships stands in the ontology",
        response_model=RelationshipChecksResponse, response_model_exclude_none=True)
    def check_relationships(
        body: RelationshipChecksRequest, catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    ) -> dict[str, Any]:
        """Each relationship asked about with its standing, in the order asked.

        The question to ask before recording several relationships at once. `permitted` is a direct
        relationship of the ontology and `derived-storable` a derived one a model may store: a write
        accepts both. `derived` is derived and not stored, and `refused` is one the ontology does not
        have: a write refuses both, and the answer names what a model may store between the two types
        instead (`permitted`). A derived relationship names the chains of direct relationships it
        follows from (`routes`, with `more_routes` counting any beyond those named). A name that is no
        type of the ontology is listed under `unknown`.

        A read: nothing is written, and the answer is the same for every repository.
        """
        return {"relationships": relationship_checks(
            catalogs.connections, catalogs.ontology.all_entity_type_names(),
            catalogs.ontology.all_connection_type_names(), asked(body.relationships),
        )}

    @router.get("/api/write-help", tags=[TAG_TAXONOMY], summary="Catalog of writable types",
        response_model=WriteHelpResponse)
    def get_write_help() -> dict[str, Any]:
        from src.infrastructure.write.artifact_write.help import write_help

        return write_help()


def _not_a_connection_endpoint(field: str) -> ApiError:
    """A document or diagram reference named as a connection endpoint.

    422 rather than the 200-with-an-error-string this used to answer: the whole operation failed, and a
    success status carrying an error is only defensible for a mixed result that says which parts
    succeeded. Nothing here succeeded.
    """
    message = (
        "document/diagram global-artifact-references are not valid connection endpoints"
    )
    return ApiError(
        422, "validation_error", message,
        ValidationErrorDetails(field_errors=[FieldError(field=field, message=message)]),
    )

def _resolve_effective_type(
        artifact_id: str | None, declared_type: str, catalogs: RuntimeCatalogs
    ) -> tuple[str, bool]:
    if artifact_id is None:
        return declared_type, False
    repo = s.maybe_get_repo()
    if repo is None:
        return declared_type, False
    record = repo.get_entity(artifact_id)
    if record is None or not is_internal_entity_type(record.artifact_type, catalogs.ontology):
        return declared_type, False
    if not proxies_an_entity(record.extra):
        return declared_type, True
    entity_type = record.extra.get(GLOBAL_ARTIFACT_ENTITY_TYPE)
    return (entity_type if isinstance(entity_type, str) and entity_type else declared_type), False

