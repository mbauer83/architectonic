"""What a portable file of a stored diagram holds beside its picture, read the way the diagram's editor reads it.

The elements are the ones the picture draws, resolved through the repository the transport hands in — the
reader's own view of it — so an element the reader may not read is not listed, and its name, summary and
attributes are not added to what the picture already shows. The relations are the ones the picture draws
(`picture_context.drawn_relations`), each with whether its type has a direction, from the diagram type's
connection catalogue, which is where the live reader learns it too.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.artifacts.parsing import parse_entity_content_sections
from src.application.modeling.diagram_kind_palette import diagram_kind_connection_types
from src.domain.diagrams.portable_reading import (
    PortableElement,
    PortableReading,
    PortableRelation,
    exported_attributes,
)
from src.domain.ontology_representation.artifact_types import DiagramRecord, EntityRecord
from src.infrastructure.picture_reading.picture_context import (
    drawn_entities,
    drawn_records,
    drawn_relations,
    held_record_scope,
)
from src.infrastructure.picture_reading.sources import PictureSources


def portable_reading(
    sources: PictureSources,
    record: DiagramRecord,
    puml: str,
    *,
    diagram_entities: Mapping[str, object],
    classification: str | None,
    exported_at: str,
) -> PortableReading:
    """What the portable file of *record*, whose body is *puml*, holds beside its picture."""
    rows = drawn_entities(sources, record, puml)
    scope = held_record_scope(sources.catalogs, record.diagram_type)
    records = drawn_records(sources, record, [str(row["artifact_id"]) for row in rows], scope)
    undirected = {
        str(item["connection_type"])
        for item in diagram_kind_connection_types(record.diagram_type, sources.catalogs)
        if item.get("symmetric") is True
    }
    return PortableReading(
        diagram_id=record.artifact_id,
        diagram_name=record.name,
        diagram_type=record.diagram_type,
        classification=classification,
        exported_at=exported_at,
        elements=tuple(_element(rec) for rec in records.values()),
        relations=tuple(
            PortableRelation(
                artifact_id=str(row["artifact_id"]),
                source=str(row["source"]),
                target=str(row["target"]),
                conn_type=str(row["conn_type"]),
                directed=str(row["conn_type"]) not in undirected,
                source_alias=str(row["source_alias"]),
                target_alias=str(row["target_alias"]),
            )
            for row in drawn_relations(sources, record, puml, records)
        ),
        diagram_entities=dict(diagram_entities),
    )


def _element(rec: EntityRecord) -> PortableElement:
    return PortableElement(
        artifact_id=rec.artifact_id,
        name=rec.name,
        artifact_type=rec.artifact_type,
        summary=str(parse_entity_content_sections(rec.content_text)["summary"]),
        attributes=exported_attributes(rec.attributes),
        display_alias=rec.display_alias,
    )
