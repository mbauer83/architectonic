"""The filtered keyword ranking and page shared by REST and MCP."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from src.application.artifacts.repository import ArtifactRepository
from src.domain.ontology_representation.artifact_types import SearchHit
from src.domain.paging import Page, PageRequest, page_of_ranking, ranking_depth
from src.domain.search_records import ALL_SEARCHABLE_KINDS, CandidateSearchSource, RecordType, SearchableKind

SEARCH_PAGE_SIZE = 10
_DEFAULT_KINDS = ALL_SEARCHABLE_KINDS - {"connections"}


def keyword_search_page(
    repo: ArtifactRepository, query: str, *, page: PageRequest,
    domain: str | list[str] | None = None, artifact_type: str | list[str] | None = None,
    include_record_types: list[SearchableKind] | None = None, prefer_record_type: RecordType | None = None,
    strict_record_type: bool = False, visible_diagram_entity_types: frozenset[str] | None = None,
    candidate_source: CandidateSearchSource | None = None,
    order_hits: Callable[[Sequence[SearchHit]], Sequence[SearchHit]] | None = None,
) -> tuple[str, Page[SearchHit]]:
    kinds = frozenset(include_record_types) if include_record_types else _DEFAULT_KINDS
    include_candidates = "candidate-architectures" in kinds or (
        strict_record_type and prefer_record_type == "candidate-architecture"
    )
    limit = SEARCH_PAGE_SIZE if page.limit is None else page.limit
    result = repo.search_artifacts(
        query,
        limit=ranking_depth(limit, page.cursor),
        domain=domain,
        artifact_type=artifact_type,
        include_entities="entities" in kinds,
        include_connections="connections" in kinds,
        include_diagrams="diagrams" in kinds,
        include_documents="documents" in kinds,
        include_scratchpads="scratchpads" in kinds,
        include_scratchpad_notes="scratchpad-notes" in kinds,
        candidate_source=candidate_source if include_candidates else None,
        prefer_record_type=prefer_record_type,
        strict_record_type=strict_record_type,
        visible_diagram_entity_types=visible_diagram_entity_types,
    )
    hits = order_hits(result.hits) if order_hits is not None else result.hits
    return result.query, page_of_ranking(hits, limit=limit, cursor=page.cursor)
