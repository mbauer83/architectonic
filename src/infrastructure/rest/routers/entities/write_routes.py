"""The entity write routes: create, edit and delete, mounted by the entities router."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status

from src.application.entity_type_predicates import is_internal_entity_type
from src.application.runtime_catalogs import RuntimeCatalogs
from src.infrastructure.advice_wire import acknowledgements
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._deletion_answer import DELETION_WITH_RESULT, deletion_answer
from src.infrastructure.rest.routers._openapi import TAG_ENTITIES, WRITE_RESPONSES, WriteResultResponse
from src.infrastructure.rest.routers.entities._write_bodies import CreateEntityBody, EditEntityBody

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
