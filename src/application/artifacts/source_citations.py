"""Which artifacts cite a path: the by-path read, one filter for every listing surface.

The REST entity listing and the MCP artifact listing each narrow what they list to the ids this answers,
so the two surfaces agree by construction about which elements cite a file. Entities are asked through
their Properties attributes, connections through their metadata block; the question each is asked is
`CitationQuery.matches`.
"""

from __future__ import annotations

from typing import Protocol

from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.source_evidence.citation_query import CitationQuery


class CitationSource(Protocol):
    """What the read needs of a repository: its entities and its connections, unfiltered."""

    def list_entities(self) -> list[EntityRecord]: ...

    def list_connections(self) -> list[ConnectionRecord]: ...


def citing_artifact_ids(repo: CitationSource, query: CitationQuery) -> frozenset[str]:
    """The ids of the entities and connections whose source evidence answers *query*."""
    records: list[EntityRecord | ConnectionRecord] = [*repo.list_entities(), *repo.list_connections()]
    return frozenset(record.artifact_id for record in records if query.matches(record.attributes))
