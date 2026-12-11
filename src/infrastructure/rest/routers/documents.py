"""Document read and write endpoints."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from src.application.artifacts.document_part_edits import RowChangedSinceRead
from src.application.artifacts.document_schema import (
    REQUIRED_CONNECTIONS_KEY,
    SUGGESTED_CONNECTIONS_KEY,
    get_document_subdirectory,
    load_document_schemata,
)
from src.application.artifacts.document_table_rows import DocumentTables, tables_of_stored_document
from src.application.modeling.proposal_standing import standing_subject
from src.application.record_sorting import DOCUMENT_SORT_ATTRS, ordered_listing
from src.application.response_shaping import page_body
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.baseline_standing import BASELINE_STANDING
from src.domain.paging import page_after
from src.infrastructure.artifact_home_wire import FiledOnCreate, Rehomeable
from src.infrastructure.document_part_wire import (
    SectionEditBody,
    TextReplacementBody,
    stated_part,
    table_row_edits,
    tables_as_served,
)
from src.infrastructure.rest.contracts.authoring_catalogs import DocumentTypeListResponse
from src.infrastructure.rest.contracts.document_tables import DocumentTablesResponse
from src.infrastructure.rest.contracts.documents import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentSchemataResponse,
)
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._document_parts import EditDocumentTableRequest
from src.infrastructure.rest.routers._listing_query import ListingQuery
from src.infrastructure.rest.routers._openapi import (
    READ_RESPONSES,
    TAG_DOCUMENTS,
    WRITE_RESPONSES,
    DocumentTableWriteResponse,
    WriteResultResponse,
)
from src.infrastructure.rest.routers._paging import PageQuery
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root

router = APIRouter()


class CreateDocumentRequest(FiledOnCreate):
    doc_type: str
    title: str
    body: str | None = None
    keywords: list[str] | None = None
    extra_frontmatter: dict[str, object] | None = None
    version: str = "0.1.0"
    status: str = "draft"
    last_updated: str | None = None
    dry_run: bool = True


class EditDocumentRequest(Rehomeable):
    title: str | None = None
    #: The whole body. To change part of it, send `section` or `replace` instead: the rest of the
    #: stored file is then left byte for byte.
    body: str | None = None
    section: SectionEditBody | None = None
    replace: TextReplacementBody | None = None
    keywords: list[str] | None = None
    extra_frontmatter: dict[str, object] | None = None
    status: str | None = None
    version: str | None = None
    last_updated: str | None = None
    dry_run: bool = True


def _get_engagement_root() -> Path:
    root = s.maybe_engagement_root()
    if root is None:
        raise HTTPException(500, "Repository not initialized")
    return root


_FIXED_FIELDS = {"title", "status", "keywords"}


def _extra_frontmatter_fields(schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract type-specific frontmatter fields from schema (excluding fixed fields)."""
    fm = schema.get("frontmatter_schema", {})
    props = fm.get("properties", {})
    required = set(fm.get("required", []))
    return [
        {
            "name": k,
            "field_type": v.get("type", "string"),
            "array_items_type": v.get("items", {}).get("type") if v.get("type") == "array" else None,
            "required": k in required,
        }
        for k, v in props.items()
        if k not in _FIXED_FIELDS
    ]


@router.get("/api/document-types", tags=[TAG_DOCUMENTS], summary="List document types",
    # `exclude_none` because `SectionSpec.to_dict` omits what it has no value for, and the DTOs declare
    # the matching policy so the published document says so too. One policy for the whole response:
    # a schema shared by two paths cannot claim absent on one and null on the other.
    response_model=DocumentTypeListResponse, response_model_exclude_none=True)
def list_document_types() -> dict[str, object]:
    """Every document type this repository declares, type-ordered.

    An envelope rather than the bare array this used to answer with: every other collection on the
    surface answers with one, and a top-level array cannot later carry a count or a cursor.
    """
    repo_root = _get_engagement_root()
    schemata = load_document_schemata(repo_root)
    return {"document_types": [
        {
            "doc_type": doc_type,
            "abbreviation": schema.get("abbreviation", doc_type.upper()),
            "name": schema.get("name", doc_type),
            "subdirectory": get_document_subdirectory(schema, doc_type),
            "required_sections": schema.get("required_sections", []),
            "sections": schema.get("sections", []),
            "extra_frontmatter_fields": _extra_frontmatter_fields(schema),
            "required_connections": schema.get(REQUIRED_CONNECTIONS_KEY, []),
            "suggested_connections": schema.get(SUGGESTED_CONNECTIONS_KEY, []),
            "attribution": schema.get("attribution"),
        }
        for doc_type, schema in sorted(schemata.items())
    ]}


@router.get("/api/document-schemata", tags=[TAG_DOCUMENTS], summary="Document frontmatter schemata",
    response_model=DocumentSchemataResponse, response_model_exclude_none=True)
def get_document_schemata() -> dict[str, Any]:
    repo_root = _get_engagement_root()
    return load_document_schemata(repo_root)


@router.get("/api/documents", tags=[TAG_DOCUMENTS], summary="List documents",
    response_model=DocumentListResponse)
def list_documents(
    paging: PageQuery,
    listing: ListingQuery,
    doc_type: str | None = None,
    status: str | None = None,
    group: str | None = None,
    scope: str | None = None,
) -> dict[str, Any]:
    """One page of the documents the filters select, by artifact id unless `sort` names a field."""
    repo = s.get_repo()
    docs = repo.list_documents(doc_type=doc_type, status=status, group=group)
    # Tier filtering happens BEFORE totals/pagination so `total` is the facet's count.
    if scope == "global":
        docs = [d for d in docs if s.is_global(d.path)]
    elif scope == "engagement":
        docs = [d for d in docs if not s.is_global(d.path)]
    listed, ordering = ordered_listing(
        docs, fields=DOCUMENT_SORT_ATTRS, sort=listing.sort, order=listing.order,
        updated_since=listing.updated_since,
    )
    page = page_after(
        listed, key=ordering.key, limit=paging.limit, cursor=paging.cursor, direction=ordering.direction,
    )
    standing_of = s.baseline_standing_reader()
    return {
        **page_body(page),
        "items": [
            {
                "artifact_id": d.artifact_id,
                "doc_type": d.doc_type,
                "title": d.title,
                "status": d.status,
                "keywords": list(d.keywords),
                "sections": list(d.sections),
                "group": d.group,
                "is_global": s.is_global(d.path),
                "last_updated": d.last_updated,
                BASELINE_STANDING: standing_of(standing_subject(d)).to_mapping(),
            }
            for d in page.items
        ],
    }


@router.get("/api/documents/{artifact_id}", tags=[TAG_DOCUMENTS], summary="Read a document by id",
    response_model=DocumentDetailResponse, responses=READ_RESPONSES)
def read_document(
    artifact_id: str,
    section: Annotated[str | None, Query(
        description="Return the text under this second-level heading, matched case-insensitively.",
    )] = None,
) -> dict[str, Any]:
    repo = s.get_repo()
    result = repo.read_artifact(artifact_id, mode="full", section=section)
    doc = repo.get_document(artifact_id)
    if result is None or doc is None:
        raise HTTPException(404, f"Not found: {artifact_id!r}")
    result["is_global"] = s.is_global(doc.path)
    result[BASELINE_STANDING] = s.baseline_standing_reader()(standing_subject(doc)).to_mapping()
    return result


#: A create answers 201 and names the resource in ``Location``. A *dry run* created nothing, so it
#: answers 200 with its plan — declared here, because a status the handler can return that the
#: document does not mention is a contract the client cannot rely on.
_CREATE_RESPONSES: dict[int | str, Any] = {
    **WRITE_RESPONSES,
    200: {"model": WriteResultResponse, "description": "Dry-run plan; nothing was created"},
}


@router.post("/api/documents", tags=[TAG_DOCUMENTS], summary="Create a document",
    response_model=WriteResultResponse, responses=_CREATE_RESPONSES,
    status_code=status.HTTP_201_CREATED)
def create_document(req: CreateDocumentRequest, response: Response,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    from src.infrastructure.write.artifact_write.document import create_document as _create

    repo_root, registry, verifier = s.get_write_deps(catalogs)

    with _refusals_as_their_statuses():  # an unknown type and a taken name are the caller's to correct
        result = s.authorized_write(
                "documents_create_document", 
            _create,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=s.clear_caches,
            doc_type=req.doc_type,
            title=req.title,
            group=req.home(),
            body=req.body,
            keywords=req.keywords,
            extra_frontmatter=req.extra_frontmatter,
            artifact_id=None,
            version=req.version,
            status=req.status,
            last_updated=req.last_updated,
            dry_run=req.dry_run,
        )
    # A dry run created nothing, so it is a 200 describing a plan — never a 201 naming a resource
    # that does not exist. A real create names it, in Location as well as in the body.
    if result.wrote:
        response.headers["Location"] = f"/api/documents/{result.artifact_id}"
    else:
        response.status_code = status.HTTP_200_OK
    return s.write_result_to_dict(result)


@contextmanager
def _refusals_as_their_statuses() -> Iterator[None]:
    """A document write's refusals, each as the status it is. One place, for every document write.

    The refusals are the caller's, and none was translated: a bare `ValueError` reached the error
    middleware and became a non-disclosing 500, so "you named a document that is not there" was
    indistinguishable from "the server broke" — on the one status a client can neither retry nor
    correct for. The entity edit beside it has always done this; the document edit never did, and
    nothing noticed because nothing had ever requested the route.
    """
    from src.infrastructure.write.artifact_write.document import DocumentNotFoundError

    try:
        yield
    except DocumentNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RowChangedSinceRead as exc:
        # Another writer changed the row first. A conflict and not a bad request: the same edit,
        # made on what the row holds now, is a good one.
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.patch("/api/documents/{artifact_id}", tags=[TAG_DOCUMENTS], summary="Edit a document",
    response_model=WriteResultResponse, responses=WRITE_RESPONSES)
def edit_document(artifact_id: str, req: EditDocumentRequest,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Edit a document's fields, its whole body, or one part of its body.

    `section` replaces what stands under one heading; `replace` replaces an exact text that must
    occur as often as `expected_matches` says. Either leaves the rest of the stored file byte for
    byte. A link may be written with an artifact id where its path would go — `[label](ADR@…)` —
    and is stored as the relative path.
    """
    from src.infrastructure.write.artifact_write.document import edit_document as _edit

    repo_root, registry, verifier = s.get_write_deps(catalogs)

    with _refusals_as_their_statuses():
        result = s.authorized_write(
            "documents_update_document",
            _edit,
            assert_write_root=assert_engagement_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=s.clear_caches,
            artifact_id=artifact_id,
            # A reference to a promoted document lives in the model tree, not under `docs/`.
            registry=registry,
            repo=s.maybe_get_repo(),
            title=req.title,
            group=req.group,
            body=req.body,
            part=stated_part(req.section, req.replace),
            keywords=req.keywords,
            extra_frontmatter=req.extra_frontmatter,
            status=req.status,
            version=req.version,
            last_updated=req.last_updated,
            dry_run=req.dry_run,
        )
    return s.write_result_to_dict(result)


def _tables_of(artifact_id: str) -> DocumentTables:
    doc = s.get_repo().get_document(artifact_id)
    if doc is None:
        raise HTTPException(404, f"Not found: {artifact_id!r}")
    return tables_of_stored_document(doc.path, doc.doc_type, [_get_engagement_root()])


@router.get("/api/documents/{artifact_id}/tables", tags=[TAG_DOCUMENTS],
    summary="Read the rows of a document's typed tables",
    response_model=DocumentTablesResponse, responses=READ_RESPONSES)
def list_document_tables(artifact_id: str) -> dict[str, Any]:
    """Each table the document's type declares, with the rows this document holds of it.

    A row's `values` are what an edit of that row states as `based_on`.
    """
    return tables_as_served(_tables_of(artifact_id))


@router.patch("/api/documents/{artifact_id}/tables/{table}", tags=[TAG_DOCUMENTS],
    summary="Add, change and remove rows of a document's typed table",
    response_model=DocumentTableWriteResponse, responses=WRITE_RESPONSES)
def edit_document_table(artifact_id: str, table: str, req: EditDocumentTableRequest,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Edit rows of one declared table by row id, leaving every other line of the document as it is.

    A change or a removal states the row it was based on. Where the row has since changed, the
    request is refused with 409 naming the row and both values, and nothing is written; edits of
    other rows are unaffected by it. An added row takes the next id, answered in `added_row_ids`.
    A refused write answers every finding. One that is written answers under `verification.issues`
    the warnings it caused and the warnings about the table written, and counts in
    `verification.other_warnings` the warnings the document already had elsewhere.
    """
    from src.infrastructure.write.artifact_write.document import edit_document as _edit

    repo_root, registry, verifier = s.get_write_deps(catalogs)

    # The same write function as the edit above, stating a part and no field: a row edit is a
    # document edit, verified and gated as one.
    with _refusals_as_their_statuses():
        result = s.authorized_write(
            "documents_update_document_table",
            _edit,
            assert_write_root=assert_engagement_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=s.clear_caches,
            artifact_id=artifact_id,
            registry=registry,
            repo=s.maybe_get_repo(),
            part=table_row_edits(table, req.rows),
            title=None,
            body=None,
            keywords=None,
            extra_frontmatter=None,
            status=None,
            version=None,
            last_updated=None,
            dry_run=req.dry_run,
        )
    return s.write_result_to_dict(result) | {"added_row_ids": list(getattr(result, "added_row_ids", []))}


#: A committed deletion has nothing to report, so 204 is the declared status and there is no
#: response model — FastAPI refuses one, correctly, because a 204 may not carry a body. A *dry
#: run* has its plan to report, so it answers 200, declared as an alternative outcome rather than
#: smuggled into the 204.
_DELETE_RESPONSES: dict[int | str, Any] = {
    **WRITE_RESPONSES,
    200: {"model": WriteResultResponse, "description": "Dry-run plan; nothing was deleted"},
}


@router.delete("/api/documents/{artifact_id}", tags=[TAG_DOCUMENTS], summary="Delete a document",
    response_model=None, responses=_DELETE_RESPONSES, status_code=status.HTTP_204_NO_CONTENT)
def delete_document(artifact_id: str, response: Response, dry_run: bool = True,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any] | None:
    from src.infrastructure.write.artifact_write.document import DocumentNotFoundError
    from src.infrastructure.write.artifact_write.document import delete_document as _delete

    repo_root, _, _ = s.get_write_deps(catalogs)

    # Same translation as the edit above, and the same reason: deleting a document that is not there
    # is the caller naming the wrong address, which is a 404 and was a 500.
    try:
        result = s.authorized_write(
            "documents_delete_document",
            _delete,
            repo_root=repo_root,
            clear_repo_caches=s.clear_caches,
            artifact_id=artifact_id,
            dry_run=dry_run,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    # A deletion has nothing to say, so it says nothing. A *dry-run* deletion has the plan to
    # report, which is a body — and a body needs a status that permits one.
    if dry_run:
        response.status_code = status.HTTP_200_OK
        return s.write_result_to_dict(result)
    return None
