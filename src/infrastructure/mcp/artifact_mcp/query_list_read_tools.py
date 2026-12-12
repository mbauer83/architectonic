from typing import Literal

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.artifacts._search import ALL_SEARCHABLE_KINDS
from src.application.artifacts.document_table_rows import tables_of_stored_document
from src.application.artifacts.source_citations import citing_artifact_ids
from src.application.entity_type_predicates import is_internal_entity_type
from src.application.modeling.enterprise_reference import through_proxy
from src.application.modeling.proposal_standing import (
    standing_reader,
    standing_subject_by_id,
)
from src.application.modeling.stored_relationship_standing import RELATIONSHIP_STANDING, stored_standing
from src.application.record_sorting import SUMMARY_SORT_ATTRS, ordered_listing
from src.application.repository_confinement import is_enterprise_owned
from src.application.response_contract import Detail
from src.application.response_shaping import hoisted_page_body
from src.domain.baseline_standing import BASELINE_STANDING
from src.domain.modules.catalogs import OntologyCatalog
from src.domain.paging import DEFAULT_LIMIT, MAX_LIMIT, page_after
from src.domain.source_evidence.citation_query import citation_query_asked
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.document_part_wire import tables_as_served
from src.infrastructure.mcp.artifact_mcp.context import (
    RepoScope,
    expand_artifact_id,
    repo_cached,
    resolve_repo_roots,
    resolve_repo_selection,
    roots_key,
)
from src.infrastructure.mcp.artifact_mcp.diagram_read import diagram_as_read
from src.infrastructure.mcp.artifact_mcp.record_projection import artifact_summary_fields, project_artifact_record
from src.infrastructure.mcp.read_tool_responses import page_size
from src.infrastructure.mcp.retired_argument_names import still_accepted
from src.infrastructure.mcp.tool_annotations import READ_ONLY

#: What a row is looked up by: never hoisted into `every_row`, even where a page shares it.
_IDENTITY = frozenset({"artifact_id"})


def _validate_group_scope(
    group: str | None,
    include_record_types: list[Literal["entities", "connections", "diagrams", "documents"]] | None,
) -> None:
    """Raise ValueError if group is requested on a mixed-family query."""
    if group is None:
        return
    selected = set(include_record_types) if include_record_types else {"entities"}
    if len(selected) > 1:
        raise ValueError(
            f"group filter requires a single-family include_record_types; "
            f"got {sorted(selected)}. Pass one of: entities, connections, diagrams, documents."
        )


def _include_flags(
    include_record_types: list[Literal["entities", "connections", "diagrams", "documents"]] | None,
    *,
    default: tuple[str, ...],
) -> tuple[bool, bool, bool, bool]:
    """Return (include_entities, include_connections, include_diagrams, include_documents).

    Uses the same canonical ALL_SEARCHABLE_KINDS set as the search path (WU-A2/A3).
    Entities are a normal member of the set — no implicit always-on behaviour.
    """
    selected = frozenset(include_record_types or default) & ALL_SEARCHABLE_KINDS
    return (
        "entities" in selected,
        "connections" in selected,
        "diagrams" in selected,
        "documents" in selected,
    )


def _names_an_internal_type(artifact_type: str | list[str] | None, ontology: OntologyCatalog) -> bool:
    """Whether the listing was asked for an internal type by name."""
    named = [artifact_type] if isinstance(artifact_type, str) else artifact_type or []
    return any(is_internal_entity_type(name, ontology) for name in named)


def register_query_list_read_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        name="artifact_query_list_artifacts",
        title="Artifact Query: List Artifacts",
        description=(
            "List artifacts (metadata-only) with AND-semantics filters, one page at a time, by "
            "artifact_id unless sort names a field. include_record_types defaults to ['entities']. "
            "artifact_type filters each listed kind by its type, including a connection's conn_type. "
            "Use a diagram type (c4-container, …; 'diagram' matches every diagram) or a document type "
            "(adr, standard, …) to filter those kinds. "
            "sort: name, type, status, record_type or last_updated; order: asc or desc. "
            "updated_since: only what was written at or after that moment (UTC), YYYY-MM-DD or "
            "YYYY-MM-DDTHH:MM:SSZ — 'what changed since'; an artifact with no write stamp is left out. "
            f"limit per answer (default {DEFAULT_LIMIT}, at most {MAX_LIMIT}); total counts every "
            "match, and next_cursor, when not null, is passed back as cursor for the next page. "
            "A field every row on the page has alike is stated once in every_row instead of on each "
            "row. Pass fields=[...] to project only the keys you need. "
            "Canonical field names: artifact_id (also accepts 'id'), artifact_type, name, version, "
            "status, record_type, host_diagram_id, group, last_updated, baseline_standing, is_global. "
            "For an entity, is_global is true when the enterprise repository owns it. "
            "A row names the artifact; artifact_query_read_artifact describes it, file path included. "
            "Domain values (case-insensitive): 'common', 'motivation', 'strategy', 'business', "
            "'application', 'technology', 'implementation'; "
            "for diagram-only types, domain = diagram type name (e.g. 'activity')."
            "\n\nsource_path: only what cites this path in its source evidence (`Source Paths` on an "
            "entity, the metadata block of a connection): a file, or a directory ending in '/', relative to "
            "the repository root. A cited directory covers every file under it; a directory asked for also "
            "matches what is cited under it. source_repository narrows it to citations of one repository, "
            "compared without scheme, login, '.git' suffix or trailing '/'; absent, every cited repository "
            "is searched."
            "\n\ngroup: filter to a specific model-project / diagram-collection / document-collection "
            "slug. Only valid when include_record_types contains a single family."
            "\n\nhost_diagram_id in results: null = model entity (standalone file, shareable). "
            "non-null = diagram-only entity (no file; lives in that diagram's diagram-entities; "
            "edit via artifact_edit_diagram)."
            "\n\nrepo_scope echoes the selection and defaults to both (engagement + enterprise). "
            "For an entity, is_global is true when the enterprise repository owns it."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_list_artifacts(
        *,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
        artifact_type: str | list[str] | None = None,
        domain: str | list[str] | None = None,
        status: str | list[str] | None = None,
        include_record_types: list[Literal["entities", "connections", "diagrams", "documents"]] | None = None,
        group: str | None = None,
        fields: list[str] | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        sort: Literal["name", "type", "status", "record_type", "last_updated"] | None = None,
        order: Literal["asc", "desc"] = "asc",
        updated_since: str | None = None,
        source_path: str | None = None,
        source_repository: str | None = None,
    ) -> dict[str, object]:
        _validate_group_scope(group, include_record_types)
        cited = citation_query_asked(source_path, source_repository)
        roots, enterprise_root = resolve_repo_selection(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        key = roots_key(roots)
        repo = repo_cached(key)
        include_entities, include_connections, include_diagrams, include_documents = _include_flags(
            include_record_types,
            default=("entities",),
        )
        summaries = repo.list_artifacts(
            artifact_type=artifact_type,
            domain=domain,
            status=status,
            include_entities=include_entities,
            include_connections=include_connections,
            include_diagrams=include_diagrams,
            include_documents=include_documents,
        )
        # Apply group filter in-memory (list_artifacts is summary-only — group field available)
        if group is not None:
            summaries = [s for s in summaries if s.group == group]
        if cited is not None:
            cited_ids = citing_artifact_ids(repo, cited)
            summaries = [s for s in summaries if s.artifact_id in cited_ids]
        # A promoted element's proxy is system-managed and stands for the enterprise element, which is listed
        # under its own id: as REST lists entities, the proxy is not listed, so no caller is handed its id. A
        # caller who names the internal type asks for the proxies themselves, and is given them.
        ontology = process_runtime_catalogs().ontology
        if not _names_an_internal_type(artifact_type, ontology):
            summaries = [
                s for s in summaries
                if s.record_type != "entity" or not is_internal_entity_type(s.artifact_type, ontology)
            ]
        listed, ordering = ordered_listing(
            summaries, fields=SUMMARY_SORT_ATTRS, sort=sort, order=order, updated_since=updated_since,
        )
        page = page_after(
            listed, key=ordering.key, limit=page_size("artifact_query_list_artifacts", limit), cursor=cursor,
            direction=ordering.direction,
        )
        standing_of = standing_reader(repo)
        rows = [
            project_artifact_record({
                **artifact_summary_fields(s, enterprise_root),
                # A summary is built from one record and cannot know what is proposed against it, so
                # the standing is added where the repository is in scope rather than inside it.
                BASELINE_STANDING: standing_of(standing_subject_by_id(repo, s.artifact_id)).to_mapping(),
            }, fields)
            for s in page.items
        ]
        # A field the caller named stays on the row: it asked for it there.
        return hoisted_page_body(page, rows, keep=_IDENTITY | frozenset(fields or ()))

    @mcp.tool(
        name="artifact_query_read_artifact",
        title="Artifact Query: Read Artifact",
        description=(
            "Read one artifact by artifact_id. "
            "Accepts both full form (PREFIX@epoch.random.slug) and short form (PREFIX@epoch.random). "
            "detail='summary': frontmatter + content snippet. "
            "detail='full': full content and display blocks; for a diagram, `puml` (its body, as "
            "artifact_edit_diagram takes it) and `extra` (its record: diagram-entities, connections, bindings, "
            "layout and the rest), each stated once, with its `revision` (what artifact_patch_diagram and "
            "artifact_replace_diagram take as base_revision). "
            + still_accepted("mode") +
            "section= answers one part with its content, whatever detail says: a document's ## section by its "
            "heading, or one of a diagram's `sections` (`puml`, or a key of its record such as "
            "diagram-entities). Both kinds list their `sections`; a diagram too large to read whole is read "
            "section by section."
            "\n\nA connection states its relationship_standing: 'direct', or 'derived' where the ontology "
            "derives the relationship from a chain of direct ones."
            "\n\nDiagram-only entities (host_diagram_id present): no standalone file; "
            "lives inside that diagram's diagram-entities only. "
            "Edit via artifact_edit_diagram on the owning diagram."
            "\n\nrepo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_read_artifact(
        artifact_id: str,
        *,
        detail: Detail = "summary",
        section: str | None = None,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
    ) -> dict[str, object] | None:
        roots, enterprise_root = resolve_repo_selection(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        key = roots_key(roots)
        repo = repo_cached(key)
        resolved_id = expand_artifact_id(repo, artifact_id)
        # A section asked for by name is answered with its content, whatever `detail` says.
        result = repo.read_artifact(resolved_id, mode="full" if section else detail, section=section)
        if result is None:
            return {
                "error": f"Artifact '{artifact_id}' not found (scope {repo_scope})",
                "repo_scope": repo_scope,
            }
        if result.get("record_type") == "entity":
            entity = repo.get_entity(str(result["artifact_id"]))
            if entity is not None:
                result["is_global"] = is_enterprise_owned(entity.path, enterprise_root)
        if result.get("record_type") == "connection":
            # Both ends as REST shows them: an end at a promoted element's proxy is the element it stands for.
            for end in ("source", "target"):
                result[end] = through_proxy(str(result.get(end) or ""), repo)[0]
            standing = stored_standing(
                process_runtime_catalogs().connections.relationship_standing,
                repo, str(result["source"]), str(result["target"]), str(result.get("conn_type") or ""),
            )
            if standing is not None:
                result[RELATIONSHIP_STANDING] = standing
        if result.get("record_type") == "diagram" and (diagram := repo.get_diagram(resolved_id)) is not None:
            result = diagram_as_read(result, diagram.extra, section)
        result["repo_scope"] = repo_scope
        result[BASELINE_STANDING] = (
            standing_reader(repo)(standing_subject_by_id(repo, resolved_id)).to_mapping()
        )
        return result

    @mcp.tool(
        name="artifact_query_document_tables",
        title="Artifact Query: Document Tables",
        description=(
            "Read the rows of the typed tables a document's type declares. For each declared table: "
            "its section, whether the document holds it, and its rows as row_id and values — every "
            "stated cell's typed value by column name (an artifact id for a reference column, a row "
            "id for a row column, a list where the column takes several). A cell that cannot be read "
            "as its column's type is given as its text, with the reason under unreadable. "
            "A row's values are what artifact_edit_document_table takes as based_on when that row is "
            "changed or removed. Empty for a document whose type declares no table."
            "\n\nartifact_id: full or short form. repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_document_tables(
        artifact_id: str,
        *,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
    ) -> dict[str, object]:
        roots = resolve_repo_roots(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        repo = repo_cached(roots_key(roots))
        document = repo.get_document(expand_artifact_id(repo, artifact_id))
        if document is None:
            return {
                "error": f"Document '{artifact_id}' not found (scope {repo_scope})",
                "repo_scope": repo_scope,
            }
        return {
            "artifact_id": document.artifact_id,
            **tables_as_served(tables_of_stored_document(document.path, document.doc_type, roots)),
        }
