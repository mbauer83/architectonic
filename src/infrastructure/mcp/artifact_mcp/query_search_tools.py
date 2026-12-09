from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.artifacts.keyword_search import SEARCH_PAGE_SIZE, keyword_search_page
from src.application.modeling.proposal_standing import standing_reader, standing_subject
from src.application.response_shaping import hoisted_page_body
from src.domain.baseline_standing import BASELINE_STANDING
from src.domain.ontology_representation.artifact_types import (
    ScratchpadNoteRecord,
    ScratchpadRecord,
)
from src.domain.paging import MAX_LIMIT, PageRequest
from src.domain.search_records import CandidateArchitectureSearchRecord, RecordType, SearchableKind
from src.infrastructure.candidates.search import candidate_search_records
from src.infrastructure.mcp.artifact_mcp.context import RepoScope, repo_cached, resolve_repo_selection, roots_key
from src.infrastructure.mcp.artifact_mcp.record_projection import artifact_summary_fields, project_artifact_record
from src.infrastructure.mcp.tool_annotations import READ_ONLY

#: A row keeps its identity whatever every other row shares, so a reader can look it up.
_IDENTITY = frozenset({"artifact_id"})


def register_query_search_tools(mcp: MCPServer) -> None:
    @mcp.tool(
        name="artifact_query_search_artifacts",
        title="Artifact Query: Search Artifacts",
        description=(
            "Search artifacts and candidate architectures by text query. "
            "Keyword-scored: semantic search is not available in this build. "
            "Returns one page of ranked hits (score + summary record), best first: "
            f"limit per answer (default {SEARCH_PAGE_SIZE}, at most {MAX_LIMIT}); next_cursor, when not "
            "null, is passed back as cursor for the next page of the same ranking, and total counts the "
            "hits ranked so far. A field every hit on the page shares is stated once in every_row. "
            "\n\nFilters: limit, domain, artifact_type, include_record_types, prefer_record_type, strict_record_type. "
            "artifact_type narrows entities, connections, diagrams and documents by their type. "
            "A connection's type is its conn_type. A diagram's type is its "
            "diagram type (c4-container, …; 'diagram' names every diagram), a document's its doc type "
            "(adr, standard, …) — as the listing does; a scratchpad, a note and a candidate "
            "architecture have no type, so naming one leaves them out. "
            "Candidate architectures are searched by default where the caller may list them. "
            "Use include_record_types=['candidate-architectures'] to search their names, descriptions and rationale. "
            "Scratchpads and their notes are both searched by default. A pad is where thinking "
            "happened and a note is one thought, so they answer different questions: a pad's own "
            "name and description are matched, never its notes' text, and a note's own title and "
            "body are matched, never its pad's name. A note's id is "
            "`{scratchpad_id}#note/{note_id}` — read the scratchpad with scratchpad_read to see it "
            "in context. Both rank below model content, documents and diagrams on similarity, "
            "because preliminary thinking does not outrank a commitment — but a title the caller "
            "typed exactly, or one carrying every search term, ranks first whatever kind it is. "
            "Domain filter is case-insensitive; canonical lowercase values: "
            '"common", "motivation", "strategy", "business", "application", "technology", "implementation".'
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise). "
            "For an entity, is_global is true when the enterprise repository owns it."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )
    def artifact_query_search_artifacts(
        query: str,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        domain: str | list[str] | None = None,
        artifact_type: str | list[str] | None = None,
        include_record_types: (
            list[SearchableKind] | None
        ) = None,
        prefer_record_type: RecordType | None = None,
        strict_record_type: bool = False,
        fields: list[str] | None = None,
        repo_root: str | None = None,
        repo_scope: RepoScope = "both",
    ) -> dict[str, object]:
        roots, enterprise_root = resolve_repo_selection(
            repo_scope=repo_scope,
            repo_root=repo_root,
            repo_preset=None,
            enterprise_root=None,
        )
        key = roots_key(roots)
        repo = repo_cached(key)
        parsed_query, ranked = keyword_search_page(
            repo, query, page=PageRequest(limit=limit, cursor=cursor),
            domain=domain,
            artifact_type=artifact_type,
            include_record_types=include_record_types,
            prefer_record_type=prefer_record_type,
            strict_record_type=strict_record_type,
            candidate_source=lambda: candidate_search_records(roots[0] if repo_scope != "enterprise" else None),
        )

        hits: list[dict[str, object]] = []
        # One reader for the whole answer: the pending changes are gathered once, not per hit.
        standing_of = standing_reader(repo)
        for h in ranked.items:
            aid = getattr(h.record, "artifact_id", "")
            record = {
                "score": h.score,
                "record_type": h.record_type,
                "artifact_id": aid,
                # In the shared part, so every branch below carries it. Building it per branch is
                # how `is_global` came to be emitted by one hit serialiser and omitted by two.
                BASELINE_STANDING: standing_of(standing_subject(h.record)).to_mapping(),
            }
            if isinstance(h.record, CandidateArchitectureSearchRecord):
                record.update(name=h.record.name, description=h.record.description, status=h.record.status)
            elif isinstance(h.record, ScratchpadRecord):
                # A pad is addressable and readable on its own, so the answer is the address plus
                # what a caller needs to decide whether to open it.
                record.update({
                    "name": h.record.name,
                    "description": h.record.description,
                    "status": h.record.status,
                    "group": h.record.group,
                })
            elif isinstance(h.record, ScratchpadNoteRecord):
                # A note has no artifact summary to fetch: it is not an artifact, it is part of one.
                # The fields here are the same questions a summary answers — what is it called, what
                # kind is it, where does it live — asked of a note, plus the scratchpad to read next.
                record.update({
                    "name": h.record.title,
                    "artifact_type": h.record.element_type,
                    "status": h.record.status,
                    "group": h.record.group,
                    "scratchpad_id": h.record.scratchpad_id,
                    "scratchpad_name": h.record.scratchpad_name,
                    "area": h.record.area,
                })
            elif (summary := repo.summarize_artifact(aid) if aid else None) is not None:
                # Not the machine-local path: artifact_query_read_artifact states it for the one hit
                # a reader opens.
                record.update(artifact_summary_fields(summary, enterprise_root))
            hits.append(project_artifact_record(record, fields))

        # A field the caller named stays on the row: it asked for it there.
        return {
            "query": parsed_query,
            **hoisted_page_body(ranked, hits, keep=_IDENTITY | frozenset(fields or ())),
        }
