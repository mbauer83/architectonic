"""Entity read and write endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from src.application._diagram_entity_extraction import NOTHING_HELD, extract_diagram_entities
from src.application.artifacts._query_helpers import read_entity as serialize_entity
from src.application.artifacts.attribute_links import element_attribute_links
from src.application.artifacts.entity_references import diagram_reference_dicts, references_to
from src.application.artifacts.parsing import decode_entity_properties, parse_entity_content_sections
from src.application.artifacts.schema import load_attribute_schema
from src.application.artifacts.source_citations import citing_artifact_ids
from src.application.entity_type_predicates import is_internal_entity_type
from src.application.modeling.proposal_composition import composed_view
from src.application.modeling.proposal_standing import standing_subject
from src.application.read_models import EntityContextReadModel
from src.application.response_shaping import page_body
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._verifier_contribution_runner import held_record_scopes_from_catalogs
from src.application.verification.advice_report import element_advice
from src.application.viewpoints.diagram_purpose import diagrams_addressing
from src.domain.baseline_standing import BASELINE_STANDING
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.advice_wire import acknowledgements
from src.infrastructure.rest.contracts.catalog import (
    BackendIdentityResponse,
    RepositoryStatsResponse,
)
from src.infrastructure.rest.contracts.entities import (
    EntityContextResponse,
    EntityDetailResponse,
    EntityListResponse,
    EntitySchemaResponse,
)
from src.infrastructure.rest.dependencies import caller_administers_the_deployment, runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._citation_query import CitationFilter
from src.infrastructure.rest.routers._deletion_answer import DELETION_WITH_RESULT, deletion_answer
from src.infrastructure.rest.routers._listing_query import ListingQuery
from src.infrastructure.rest.routers._openapi import (
    READ_RESPONSES,
    TAG_ENTITIES,
    TAG_TAXONOMY,
    WRITE_RESPONSES,
    WriteResultResponse,
)
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.rest.routers._read_subject import artifact_a_read_should_serve
from src.infrastructure.rest.routers.entities._write_bodies import (
    CreateEntityBody,
    EditEntityBody,
)
from src.infrastructure.rest.routers.entities.listing import (
    build_entity_list_rows,
    select_entity_population,
)

router = APIRouter()


# ── Request bodies ────────────────────────────────────────────────────────────
#
# `extra="forbid"`, and no identity field. Identity is in the path now, and a body that also
# accepted it would give a caller two places to say which entity they meant — with nothing deciding
# which wins when they disagree. Forbidding extras is what turns "the id moved" from a mismatch
# nobody notices into a rejected request.


#: A create answers 201 and names the resource in ``Location``; a dry run created nothing, so it
#: answers 200 with its plan. Both are declared, because a status a handler can return that the
#: document does not mention is a contract no client can rely on.
_CREATE_RESPONSES: dict[int | str, Any] = {
    **WRITE_RESPONSES,
    200: {"model": WriteResultResponse, "description": "Dry-run plan; nothing was created"},
}

#: A committed deletion answers 204 and carries no body — FastAPI refuses a response model on one,
#: correctly. The dry-run outcome answers 200 with its plan.
_DELETE_RESPONSES: dict[int | str, Any] = {
    **WRITE_RESPONSES,
    200: {"model": WriteResultResponse, "description": DELETION_WITH_RESULT},
}


@router.get("/api/stats", tags=[TAG_TAXONOMY], summary="Repository-wide artifact counts",
    response_model=RepositoryStatsResponse)
def get_stats() -> dict[str, Any]:
    return s.get_repo().stats()


@router.get("/api/backend-identity", tags=[TAG_TAXONOMY], summary="Backend identity and workspace roots",
    response_model=BackendIdentityResponse)
def get_backend_identity(request: Request) -> dict[str, Any]:
    """Realpath-normalized served repo roots + software version.

    Consumed by `arch-repair upgrade --commit`'s guard, which refuses to run against a repo a
    running backend is currently serving; `/api/stats` carries no repo roots, hence this
    dedicated endpoint.

    The roots are where the repositories are on the server's disk, so they are told to a system
    administrator only — the single local user of a backend without accounts, or an account that
    administers the deployment — as `/admin/api/server-info` tells them (row 9.1). Anyone else is
    answered null, which every consumer reads as "cannot confirm" and refuses on.
    """
    from importlib.metadata import PackageNotFoundError  # noqa: PLC0415
    from importlib.metadata import version as _pkg_version  # noqa: PLC0415

    try:
        software_version = _pkg_version("architectonic")
    except PackageNotFoundError:
        software_version = "unknown"
    return {
        "repo_roots": (
            [str(root) for root in s.configured_roots()] if caller_administers_the_deployment(request) else None
        ),
        "software_version": software_version,
    }


@router.get("/api/entities", tags=[TAG_ENTITIES], summary="List entities (AND-filtered by scope/type/domain)",
    # `exclude_none`: the client's schema reads these optionals as *absent or value*
    # (`Schema.optional`), which is the shape the pre-DTO handler produced. A closed DTO fills an
    # unset optional with null, and `host_diagram_id: null` fails that decode — every row silently
    # dropped, so the list rendered empty with no error anywhere. The DTOs declare the same policy
    # (`NullsOmitted`) so the published document says it too; the pair is held together by
    # `tests/architecture/test_wire_null_policy.py`.
    response_model=EntityListResponse, response_model_exclude_none=True)
def list_entities(
    request: Request,
    page: PageQuery,
    listing: ListingQuery,
    domain: str | None = None,
    artifact_type: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    group: str | None = None,
    meta_ontology: str | None = None,
    cited: CitationFilter = None,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    repo = s.get_repo()
    entities = select_entity_population(
        repo,
        catalogs,
        domain=domain, artifact_type=artifact_type, status=status, group=group, scope=scope,
        allowed_types=_meta_ontology_types(meta_ontology, request),
        cited_ids=citing_artifact_ids(repo, cited) if cited is not None else None,
        sort=listing.sort, order=listing.order, updated_since=listing.updated_since, page=page,
    )
    return {**page_body(entities), "items": build_entity_list_rows(list(entities.items), repo)}


def _meta_ontology_types(meta_ontology: str | None, request: Request) -> frozenset[str] | None:
    """Entity types the named meta-ontology admits, or None for "no restriction"."""
    if not meta_ontology:
        return None
    from src.infrastructure.app_bootstrap import (  # noqa: PLC0415
        module_registry_from_app,
        resolve_meta_ontology_artifact_types,
    )
    allowed = resolve_meta_ontology_artifact_types(meta_ontology, module_registry_from_app(request.app))
    return frozenset(allowed) if allowed is not None else None


@router.get("/api/entities/{artifact_id}", tags=[TAG_ENTITIES], summary="Read one entity by id",
    # `exclude_none` for the same reason as the list read above: the client reads these optionals as
    # absent-or-value, and a null failed the decode of the *whole* record. It cost the entity detail,
    # the GSN and C4 sidebars and both relationship-authoring flows — `conn_in: null` against
    # `Schema.optional(Schema.Number)`. The DTOs declare the matching policy, so the published
    # document says so too.
    response_model=EntityDetailResponse, response_model_exclude_none=True,
    responses=READ_RESPONSES)
def read_entity(
    artifact_id: str,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    repo = s.get_repo()
    id = artifact_a_read_should_serve(artifact_id, catalogs)
    result = repo.read_artifact(id, mode="full")
    entity_rec = repo.get_entity(id)
    if result is None and "#" in id:
        diagram_id = id.split("#", 1)[0]
        diagram = repo.get_diagram(diagram_id)
        if diagram is not None:
            entity_rec = next(
                (entity for entity in extract_diagram_entities(
                    diagram, held_record_scopes_from_catalogs(catalogs).get(diagram.diagram_type, NOTHING_HELD),
                ) if entity.artifact_id == id),
                None,
            )
            if entity_rec is not None:
                result = serialize_entity(entity_rec, mode="full", roots=repo.repo_roots)
    if result is None or entity_rec is None:
        # `read_artifact` answers for an artifact of any kind; this address serves entities only.
        raise HTTPException(404, f"Not found: {id!r}")
    if entity_rec is not None:
        parsed = parse_entity_content_sections(entity_rec.content_text)
        result["summary"] = parsed["summary"]
        result["properties"] = parsed["properties"]
        result["notes"] = parsed["notes"]
        inc, sym, out = repo.connection_counts_for(id)
        result["conn_in"] = inc
        result["conn_sym"] = sym
        result["conn_out"] = out
        result["is_global"] = s.is_global(entity_rec.path)
        subject = standing_subject(entity_rec)
        result[BASELINE_STANDING] = s.baseline_standing_reader()(subject).to_mapping()
        result["advice"] = element_advice(entity_rec, repo, catalogs).as_payload(roots=repo.repo_roots)
        result["attribute_links"] = _attribute_links(entity_rec, catalogs)
        # The author's own pending change, laid over the baseline they cannot write. Without this a
        # read returns the enterprise values while the badge names fields that differ — so the next
        # edit is written over work the author cannot see, and accepting both in order undoes the
        # first. Only the view composes; the recorded change keeps the revision it was written
        # against, which is what staleness is decided from.
        # `kind="entity"`: this is the entity projection, and a reference proxying a promoted
        # document is an entity here too — its change speaks `title`, which this payload has
        # never heard of and its closed contract refuses.
        result = composed_view(result, s.pending_change_reader()(subject), kind="entity")
    return result


def _attribute_links(entity: EntityRecord, catalogs: RuntimeCatalogs) -> list[dict[str, object]]:
    return [link.as_payload() for link in element_attribute_links(entity, s.maybe_engagement_root(), catalogs)]


@router.get("/api/entities/{artifact_id}/context", tags=[TAG_ENTITIES],
    summary="Read an entity with its connection context", response_model=EntityContextResponse,
    response_model_exclude_none=True, responses=READ_RESPONSES)
def read_entity_context(
    artifact_id: str, catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> EntityContextReadModel:
    id = artifact_id
    repo = s.get_repo()
    context = repo.read_entity_context(id)
    if context is None:
        raise HTTPException(404, f"Not found: {id!r}")
    entity_rec = repo.get_entity(id)
    if entity_rec is not None:
        parsed = parse_entity_content_sections(entity_rec.content_text)
        # Decode raw cell strings to typed Python values using the attribute schema.
        repo_root = s.maybe_engagement_root()
        raw_props: dict[str, str] = parsed["properties"]
        artifact_type = entity_rec.artifact_type
        attr_schema = load_attribute_schema(repo_root, artifact_type) if repo_root else None
        prop_schemata: dict[str, dict] = (attr_schema or {}).get("properties", {}) or {}
        _raw_attr_types = entity_rec.extra.get("attribute-types")
        attr_types: dict[str, str] = (
            {k: str(v) for k, v in _raw_attr_types.items()} if isinstance(_raw_attr_types, dict) else {}
        )
        context["entity"]["summary"] = parsed["summary"]
        context["entity"]["properties"] = decode_entity_properties(raw_props, prop_schemata, attr_types)
        context["entity"]["notes"] = parsed["notes"]
        context["entity"]["is_global"] = s.is_global(entity_rec.path)
        context["entity"][BASELINE_STANDING] = (
            s.baseline_standing_reader()(standing_subject(entity_rec)).to_mapping()
        )
        context["entity"].update(references_to(entity_rec, repo))
        context["entity"]["addressed_by_diagrams"] = diagram_reference_dicts(
            diagrams_addressing(entity_rec.artifact_id, repo.list_diagrams(), catalogs.viewpoints)
        )
        context["entity"]["advice"] = element_advice(entity_rec, repo, catalogs).as_payload(roots=repo.repo_roots)
        context["entity"]["attribute_links"] = _attribute_links(entity_rec, catalogs)
    return context


@router.get("/api/entity-schemata/{artifact_type}", tags=[TAG_ENTITIES],
    summary="Effective attribute schema for a (type, specialization) pair",
    response_model=EntitySchemaResponse, response_model_exclude_none=True)
def get_entity_schemata(
    artifact_type: str,
    specialization: str = "",
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Effective attribute schema for an entity type, merged with the selected
    specialization(s)' contributed attributes — the same schema the verifier validates
    against, so the authoring form and verification can never drift.

    ``specialization`` accepts one slug or a comma-separated list (§15.2 multiple
    specializations); the merge is over the whole applied set, in order."""
    repo_root = s.maybe_engagement_root()
    if repo_root is None:
        raise HTTPException(500, "Repository not initialized")
    from src.application.artifacts.schema import (
        attribute_descriptors,
        compute_effective_attribute_schema,
        schema_all_properties,
        schema_required_properties,
    )

    applied = [slug.strip() for slug in specialization.split(",") if slug.strip()]
    schema, conflicts = compute_effective_attribute_schema(
        repo_root,
        artifact_type,
        applied or [""],
        specialization_catalog=catalogs.specializations,
        profile_registry=catalogs.profiles,
    )
    # `quarantined` is a derived read of the SAME conflicts channel (not a parallel one):
    # a non-empty conflict set means this (type, specialization) pair is Class B quarantined,
    # so the write boundary (WU-Q3) will refuse a create/edit for it. The GUI reads this to
    # show a banner and disable submit (WU-S2); the flag only explains a refusal the backend
    # already guarantees (PLAN §3 P8).
    quarantined = bool(conflicts)
    if schema is None:
        return {
            "artifact_type": artifact_type,
            "specialization": specialization,
            "schema": None,
            "properties": [],
            "required": [],
            "descriptors": {},
            "conflicts": conflicts,
            "quarantined": quarantined,
        }
    return {
        "artifact_type": artifact_type,
        "specialization": specialization,
        "schema": schema,
        "properties": schema_all_properties(schema),
        "required": schema_required_properties(schema),
        "descriptors": attribute_descriptors(schema),
        "conflicts": conflicts,
        "quarantined": quarantined,
    }


@router.post("/api/entities", tags=[TAG_ENTITIES], summary="Create an entity (dry-run or committed)",
    response_model=WriteResultResponse, responses=_CREATE_RESPONSES,
    status_code=status.HTTP_201_CREATED)
def create_entity(
    body: CreateEntityBody,
    response: Response,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    if is_internal_entity_type(body.artifact_type, catalogs.ontology):
        raise HTTPException(400, "global-artifact-reference entities cannot be created directly")
    repo_root, _registry, verifier = s.get_write_deps(catalogs)
    from src.infrastructure.write.artifact_write.entity import create_entity as _create

    try:
        result = s.authorized_write(
            "entities_create_entity", 
            _create,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=s.clear_caches,
            artifact_type=body.artifact_type,
            name=body.name,
            group=body.home(),
            summary=body.summary,
            properties=body.properties,
            attribute_types=body.attribute_types,
            notes=body.notes,
            keywords=body.keywords,
            specializations=body.specializations,
            accepted_advice=acknowledgements(body.accepted_advice),
            artifact_id=None,
            version=body.version,
            status=body.status,
            last_updated=None,
            dry_run=body.dry_run,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    # A dry run created nothing, so it is a 200 describing a plan — never a 201 naming a resource
    # that does not exist. A real create names it, in Location as well as in the body.
    if result.wrote:
        response.headers["Location"] = f"/api/entities/{result.artifact_id}"
    else:
        response.status_code = status.HTTP_200_OK
    return s.write_result_to_dict(result)


@router.patch("/api/entities/{artifact_id}", tags=[TAG_ENTITIES], summary="Edit an entity (partial update)",
    response_model=WriteResultResponse, responses=WRITE_RESPONSES)
def edit_entity(artifact_id: str, body: EditEntityBody,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    repo_root, registry, verifier = s.get_write_deps(catalogs)
    from src.infrastructure.write.artifact_write.entity_edit import _UNSET
    from src.infrastructure.write.artifact_write.entity_edit import edit_entity as _edit

    provided = body.model_fields_set
    try:
        result = s.authorized_write(
            "entities_update_entity", 
            _edit,
            repo_root=repo_root,
            registry=registry,
            verifier=verifier,
            clear_repo_caches=s.clear_caches,
            artifact_id=artifact_id,
            # Editing an artifact this repository does not own records a change against it instead
            # of writing; recording one means reading what is already pending.
            repo=s.maybe_get_repo(),
            name=body.name,
            # `None` means "leave it where it is", which is what an absent field decodes to — so a
            # plain pass-through says re-home only when a caller asked for one.
            group=body.group,
            summary=body.summary if "summary" in provided else _UNSET,
            properties=body.properties if "properties" in provided else _UNSET,
            attribute_types=body.attribute_types if "attribute_types" in provided else _UNSET,
            notes=body.notes if "notes" in provided else _UNSET,
            keywords=body.keywords if "keywords" in provided else _UNSET,
            specializations=body.specializations if "specializations" in provided else _UNSET,
            accepted_advice=acknowledgements(body.accepted_advice) if "accepted_advice" in provided else _UNSET,
            version=body.version,
            status=body.status,
            dry_run=body.dry_run,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return s.write_result_to_dict(result)


@router.delete("/api/entities/{artifact_id}", tags=[TAG_ENTITIES], summary="Delete an entity",
    response_model=None, responses=_DELETE_RESPONSES, status_code=status.HTTP_204_NO_CONTENT)
def delete_entity(
    artifact_id: str, response: Response, dry_run: bool = True,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any] | None:
    repo_root, registry, _verifier = s.get_write_deps(catalogs)
    from src.infrastructure.write.artifact_write.entity_delete import delete_entity as _delete

    try:
        result = s.authorized_write(
            "entities_delete_entity", 
            _delete,
            repo_root=repo_root,
            registry=registry,
            clear_repo_caches=s.clear_caches,
            artifact_id=artifact_id,
            dry_run=dry_run,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return deletion_answer(result, response, dry_run=dry_run)
