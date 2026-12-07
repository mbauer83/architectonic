"""Selecting and shaping the entity population a browse list shows.

One place decides *which* entities are browsable, because two answers would drift: the
group sidebar's member counts and the list a user sees after clicking that group are the same
population by construction, not by coincidence.
"""

from __future__ import annotations

from typing import Any

from src.application.artifacts.query import ArtifactRepository
from src.application.entity_type_predicates import is_assurance_entity_type, is_internal_entity_type
from src.application.modeling.proposal_standing import standing_subject
from src.application.record_sorting import ENTITY_SORT_ATTRS, ordered_listing
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.paging import Page, PageRequest, page_after
from src.infrastructure.rest.routers import state as s


def browsable_entities(
    records: list[EntityRecord], catalogs: RuntimeCatalogs, *, scope: str | None = None
) -> list[EntityRecord]:
    """The model-entity catalog: what browsing entities means.

    Excluded, and why: diagram-owned entities (swimlanes, lifelines, actions, …) live inside a
    diagram's frontmatter — indexed so they are queryable in-diagram, but they have no file of
    their own and are not standalone model entities. Internal types (global artifact
    references) are plumbing the promotion machinery creates. Assurance types belong to the
    assurance product area, which browses them through its own surface.

    ``scope`` narrows by repository tier: ``"global"`` to the enterprise repository,
    ``"engagement"`` to the local one, anything else (including None) spans both.
    """
    return [
        record for record in records
        if record.host_diagram_id is None
        and not is_internal_entity_type(record.artifact_type, catalogs.ontology)
        and not is_assurance_entity_type(record.artifact_type, catalogs.module_catalog)
        and _matches_tier(record, scope)
    ]


def _matches_tier(record: EntityRecord, scope: str | None) -> bool:
    if scope == "global":
        return s.is_global(record.path)
    if scope == "engagement":
        return not s.is_global(record.path)
    return True


def engagement_model_catalog(
    records: list[EntityRecord], catalogs: RuntimeCatalogs
) -> list[EntityRecord]:
    """The engagement-side model-entity catalog — the exact population
    `/api/entities?scope=engagement` lists, shared with `/api/groups`'s member counts so a
    sidebar badge can never disagree with what opening that group shows."""
    return browsable_entities(records, catalogs, scope="engagement")


def select_entity_population(
    repo: ArtifactRepository,
    catalogs: RuntimeCatalogs,
    *,
    domain: str | None,
    artifact_type: str | None,
    status: str | None,
    group: str | None,
    scope: str | None,
    allowed_types: frozenset[str] | None,
    sort: str | None,
    order: str,
    page: PageRequest,
    updated_since: str | None = None,
    cited_ids: frozenset[str] | None = None,
) -> Page[EntityRecord]:
    """The page of the filtered, ordered population a list request describes.

    Ordering over the whole population and cutting the page afterwards is what makes a sorted column
    mean "the newest in the repository" rather than "the newest on this page"; the cursor continues
    after the last record's key in that order, so a write between pages repeats and skips nothing.
    ``cited_ids``, when given, keeps only those ids: the by-path read's answer, which the MCP listing
    narrows to as well.
    """
    records = browsable_entities(
        repo.list_entities(domain=domain, artifact_type=artifact_type, status=status, group=group),
        catalogs,
        scope=scope,
    )
    if allowed_types is not None:
        records = [record for record in records if record.artifact_type in allowed_types]
    if cited_ids is not None:
        records = [record for record in records if record.artifact_id in cited_ids]
    listed, ordering = ordered_listing(
        records, fields=ENTITY_SORT_ATTRS, sort=sort, order=order, updated_since=updated_since,
    )
    return page_after(listed, key=ordering.key, limit=page.limit, cursor=page.cursor, direction=ordering.direction)


def build_entity_list_rows(entities: list[EntityRecord], repo: ArtifactRepository) -> list[dict[str, Any]]:
    counts = s.build_conn_counts_for_entities(repo, [e.artifact_id for e in entities])
    standing_of = s.baseline_standing_reader()
    return [
        s.entity_to_summary(e, counts, standing=standing_of(standing_subject(e)))
        for e in entities
    ]
