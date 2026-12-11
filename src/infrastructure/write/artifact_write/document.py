from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.application.artifacts.document_part_edits import DocumentEditRefused, PartEdit, TableRowEdits
from src.application.artifacts.document_schema import (
    document_id_prefix,
    get_document_schema,
    get_document_subdirectory,
)
from src.application.artifacts.query import ArtifactRepository
from src.application.document_links import id_links_expanded, relocated_links
from src.application.identifier_allocator import get_default_allocator
from src.application.repository_confinement import path_inside
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.config.repo_paths import DOCS
from src.domain.repository.groups import UNCATEGORIZED
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file_atomically

from ._artifact_deduplication import extract_friendly_slug, repository_apart_from_this_write, validate_document_unique
from ._document_group_move import _doc_dir, _resolve_document_group_path, commit_document_move
from ._document_part_edit import (
    DocumentPartWriteResult,
    artifact_paths,
    edit_part,
    read_as_stored,
    with_frontmatter,
)
from ._document_placeholder import _build_placeholder_body, _declared_tables, _validate_section_templates
from ._document_text import (
    _MANAGED_DOC_FM_KEYS,
    REFERENCES_HEADING,
    DocumentNotFoundError,
    _document_frontmatter_yaml,
    _dump_yaml_text,
    _format_document_markdown,
    _resolve_document_path,
    _split_document_frontmatter,
    _verification_to_document_dict,
    render_references,
)
from .boundary import assert_engagement_write_root, modification_stamp
from .coerce import as_optional_str_list
from .enterprise_edit_arguments import Interception, document_change, recorded_as_a_change
from .single_write import as_the_writer_reads, published_through_a_transaction, published_through_a_transaction_unless
from .table_write_findings import table_write_verification
from .types import WriteResult
from .verify import document_write_allowed, verify_document_write


def _generate_document_id(abbreviation: str, title: str) -> str:
    return get_default_allocator().allocate(prefix=abbreviation, name_hint=title)


@published_through_a_transaction
def create_document(
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    doc_type: str,
    title: str,
    body: str | None,
    keywords: list[str] | None,
    extra_frontmatter: dict[str, object] | None,
    artifact_id: str | None,
    version: str,
    status: str,
    last_updated: str | None,
    dry_run: bool,
    group: str = UNCATEGORIZED,
    references: list[Path] | None = None,
) -> WriteResult:
    """*references* are model files this document points at, rendered as a `References` section.

    Data rather than a mode: an empty list and `None` mean the same thing, and the section is simply
    absent. It is the writer's job because the hrefs are relative to the document's own path, which
    only this function knows before the file exists.
    """
    assert_engagement_write_root(repo_root)

    schema = get_document_schema(repo_root, doc_type)
    if schema is None:
        raise ValueError(f"Unknown doc-type: {doc_type!r}. No schema found at .arch-repo/documents/{doc_type}.json")

    abbreviation = document_id_prefix(schema, doc_type)
    doc_subdirectory = get_document_subdirectory(schema, doc_type)
    required_sections: list[str] = schema.get("required_sections") or []
    sections_raw = schema.get("sections")
    sections: list[object] = list(sections_raw) if isinstance(sections_raw, list) else list(required_sections)

    section_templates_raw = schema.get("section_templates")
    section_templates: dict[str, str] | None = None
    if section_templates_raw is not None:
        _validate_section_templates(section_templates_raw, required_sections, doc_type)
        section_templates = section_templates_raw  # type: ignore[assignment]

    last = last_updated or modification_stamp()
    doc_id = artifact_id or _generate_document_id(abbreviation, title)
    doc_dir = _doc_dir(repo_root, doc_subdirectory, group)
    path = path_inside(repo_root, doc_dir, f"{doc_id}.md")

    friendly_slug = extract_friendly_slug(doc_id)
    repo = repository_apart_from_this_write(repo_root)
    try:
        validate_document_unique(repo, doc_type, friendly_slug)
    except ValueError as e:
        # Report validation error in preview/dry_run
        error_msg = str(e)
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=doc_id,
            content=None,
            warnings=[],
            verification={
                "valid": False,
                "issues": [
                    {
                        "severity": "error",
                        "code": "duplicate_artifact",
                        "message": error_msg,
                        "location": None,
                    }
                ],
            },
        )

    path_of = artifact_paths(repo_root, as_the_writer_reads(verifier.registry))
    actual_body = (
        id_links_expanded(body, written_to=doc_dir, path_of=path_of)
        if body
        else _build_placeholder_body(sections, section_templates, _declared_tables(repo_root, doc_type))
    )
    actual_body = actual_body.rstrip() + render_references(path, references or [])
    content = _format_document_markdown(
        artifact_id=doc_id,
        doc_type=doc_type,
        title=title,
        status=status,
        version=version,
        last_updated=last,
        keywords=keywords,
        extra_frontmatter=extra_frontmatter,
        body=actual_body,
    )

    preview_res = verify_document_write(
        verifier=verifier, desired_name=path.relative_to(repo_root / DOCS).as_posix(), content=content,
        repo_root=repo_root, written_to=doc_dir, path_of=path_of,
    )
    verification = _verification_to_document_dict(path, preview_res)

    if dry_run or not document_write_allowed(preview_res):
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=doc_id,
            content=content,
            warnings=[],
            verification=verification,
        )

    if not dry_run:
        write_file_atomically(path, content)
        clear_repo_caches(path)

    return WriteResult(
        wrote=True,
        path=path,
        artifact_id=doc_id,
        content=None,
        warnings=[],
        verification=verification,
    )


def _assert_a_part_can_be_edited(
    docs_root: Path, artifact_id: str, *, body: str | None, registry: ArtifactRegistry | None
) -> None:
    """A part edit is made on a file this repository stores, and beside no replacement of the whole."""
    if body is not None:
        raise DocumentEditRefused(
            "The edit states a whole body and a part of it. Send the body to replace it whole, or the "
            "section, text or rows to change it in part."
        )
    held_elsewhere = registry is not None and registry.find_file_by_id(artifact_id) is not None
    if _resolve_document_path(docs_root, artifact_id) is None and held_elsewhere:
        raise DocumentEditRefused(
            f"'{artifact_id}' is not a document this repository stores, so there is no file to edit in part. "
            "A change to enterprise-owned content is recorded from the document's whole body."
        )


@published_through_a_transaction_unless(recorded_as_a_change)
def edit_document(
    *,
    assert_write_root: Callable[[Path], None],
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    title: str | None,
    body: str | None,
    keywords: list[str] | None,
    extra_frontmatter: dict[str, object] | None,
    status: str | None,
    version: str | None,
    last_updated: str | None,
    group: str | None = None,
    registry: ArtifactRegistry | None = None,
    repo: ArtifactRepository | None = None,
    part: PartEdit | None = None,
    dry_run: bool,
) -> WriteResult:
    """Edit a document, or — where it is a reference to a promoted one — record a change to it.

    *part* edits one section, one text or rows of one table of the body and leaves the rest of the
    stored file byte for byte; *body* replaces the body whole. A call states one or neither.
    """
    assert_write_root(repo_root)
    docs_root = repo_root / DOCS
    if part is not None:
        _assert_a_part_can_be_edited(docs_root, artifact_id, body=body, registry=registry)

    if part is None and (recorded := document_change(
        into=Interception(registry, verifier, clear_repo_caches, repo, repo_root, artifact_id, dry_run),
        title=title, body=body, keywords=keywords, extra_frontmatter=extra_frontmatter, status=status,
        version=version, last_updated=last_updated, group=group,
    )) is not None:
        return recorded

    path = _resolve_document_path(docs_root, artifact_id)
    if path is None:
        raise DocumentNotFoundError(f"Document '{artifact_id}' not found under {docs_root}")

    fm, existing_body = _split_document_frontmatter(path.read_text(encoding="utf-8"), path)
    states_a_field = any(given is not None for given in (title, status, version, keywords)) or bool(extra_frontmatter)
    path_of = artifact_paths(repo_root, registry)
    edited = (
        edit_part(read_as_stored(path), part, repo_root=repo_root, doc_type=str(fm.get("doc-type", "")),
                  doc_path=path, path_of=path_of)
        if part is not None
        else None
    )
    fm.update({k: v for k, v in {"title": title, "status": status, "version": version, "keywords": keywords}.items()
               if v is not None})
    fm["last-updated"] = last_updated if last_updated is not None else modification_stamp()
    if extra_frontmatter:
        fm.update(extra_frontmatter)

    target_path = _resolve_document_group_path(
        repo_root=repo_root, current_path=path, doc_type=str(fm.get("doc-type", "")), group=group
    )
    moved = target_path != path

    frontmatter: dict[str, Any] = {
        "artifact_id": str(fm.get("artifact-id", artifact_id)),
        "doc_type": str(fm.get("doc-type", "")),
        "title": str(fm.get("title", "")),
        "status": str(fm.get("status", "draft")),
        "version": str(fm.get("version", "")),
        "last_updated": str(fm.get("last-updated", modification_stamp())),
        "keywords": as_optional_str_list(fm.get("keywords")),
        "extra_frontmatter": {k: v for k, v in fm.items() if k not in _MANAGED_DOC_FM_KEYS},
    }

    def _relocated(text: str) -> str:
        # A body is read where the document is and written where it is going. A collection sits
        # one directory deeper than the doc-type's own, so carried across unchanged every relative
        # link in it resolved one level short. A body sent with the move is read the same way: it
        # is an edit of the document as it stands, which is what the GUI's save sends.
        return relocated_links(text, read_from=path.parent, written_to=target_path.parent, moves={path: target_path})

    content = (
        with_frontmatter(
            edited.content,
            stamp_line=_dump_yaml_text({"last-updated": frontmatter["last_updated"]}),
            whole_block=_document_frontmatter_yaml(**frontmatter) if states_a_field else None,
            relocated=_relocated,
        )
        if edited is not None
        else _format_document_markdown(
            **frontmatter,
            body=_relocated(
                id_links_expanded(body, written_to=path.parent, path_of=path_of) if body is not None else existing_body
            ),
        )
    )

    relative_path = target_path.relative_to(repo_root / DOCS).as_posix()
    preview_res = verify_document_write(
        verifier=verifier, desired_name=relative_path, content=content,
        repo_root=repo_root, written_to=target_path.parent, path_of=path_of,
    )
    verification = _verification_to_document_dict(target_path, preview_res)
    if isinstance(part, TableRowEdits) and document_write_allowed(preview_res):
        stood = verify_document_write(
            verifier=verifier, desired_name=relative_path, content=path.read_text(encoding="utf-8"),
            repo_root=repo_root, written_to=target_path.parent, path_of=path_of,
        )
        verification = table_write_verification(verification, preview_res.issues, stood.issues, part.table)
    warnings = [f"Will move document to group '{group}': {target_path}"] if moved and dry_run else []

    added_row_ids = list(edited.added_row_ids) if edited is not None else []
    if dry_run or not document_write_allowed(preview_res):
        return DocumentPartWriteResult(
            wrote=False, path=target_path, artifact_id=artifact_id, content=content,
            warnings=warnings, verification=verification, added_row_ids=added_row_ids,
        )

    if moved:
        warnings.extend(commit_document_move(
            repo_root=repo_root, old_path=path, new_path=target_path, content=content,
            group=group, clear_repo_caches=clear_repo_caches,
        ))
    else:
        write_file_atomically(target_path, content)
    clear_repo_caches(target_path)
    return DocumentPartWriteResult(
        wrote=True, path=target_path, artifact_id=artifact_id, content=None,
        warnings=warnings, verification=verification, added_row_ids=added_row_ids,
    )


@published_through_a_transaction
def delete_document(
    *,
    repo_root: Path,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    dry_run: bool,
    verifier: ArtifactVerifier | None = None,
) -> WriteResult:
    assert_engagement_write_root(repo_root)

    docs_root = repo_root / DOCS
    path = None
    named_in = as_the_writer_reads(verifier.registry) if verifier is not None else None
    if named_in is not None:
        path = named_in.find_file_by_id(artifact_id)
    if path is None:
        path = _resolve_document_path(docs_root, artifact_id)
    if path is None:
        raise DocumentNotFoundError(f"Document '{artifact_id}' not found under {docs_root}")

    if not dry_run:
        remove_file(path)
        clear_repo_caches(path)

    return WriteResult(
        wrote=not dry_run,
        path=path,
        artifact_id=artifact_id,
        content=None,
        warnings=[],
        verification={"valid": True, "issues": []},
    )


__all__ = [
    "REFERENCES_HEADING",
    "DocumentNotFoundError",
    "_build_placeholder_body",
    "_doc_dir",
    "_dump_yaml_text",
    "_format_document_markdown",
    "_resolve_document_group_path",
    "_validate_section_templates",
    "create_document",
    "delete_document",
    "edit_document",
    "render_references",
]
