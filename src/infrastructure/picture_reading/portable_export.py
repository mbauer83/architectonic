"""What a portable file of a stored diagram holds beside its picture, read the way the diagram's editor reads it.

The elements are the ones the picture draws, resolved through the repository the transport hands in — the
reader's own view of it — so an element the reader may not read is not listed, and its name, summary and
attributes are not added to what the picture already shows. The relations are the ones the picture draws
(`picture_context.drawn_relations`), each with whether its type has a direction, from the diagram type's
connection catalogue, which is where the live reader learns it too.

A diagram whose type states what its picture draws (`PortableContents`) is read through that statement
(`portable_stated`): its own items leave only where drawn, with only what is drawn of them, and its data
carries only what the reader finds them in the picture by.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.artifacts.parsing import parse_entity_content_sections
from src.application.modeling.diagram_kind_palette import diagram_kind_connection_types
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.portable_reading import (
    PortableElement,
    PortableReading,
    PortableRelation,
    PortableStamp,
    exported_attributes,
)
from src.domain.diagrams.reading_offer import ReadingOffer, served_reading
from src.domain.ontology_representation.artifact_types import DiagramRecord, EntityRecord
from src.infrastructure.picture_reading.picture_context import (
    drawn_entities,
    drawn_records,
    drawn_relations,
    held_record_scope,
)
from src.infrastructure.picture_reading.portable_stated import PortableParts, stated_parts
from src.infrastructure.picture_reading.sources import PictureSources


def portable_reading(
    sources: PictureSources,
    record: DiagramRecord,
    puml: str,
    *,
    statement: PortableContents | None,
    offer: ReadingOffer | None,
    diagram_entities: Mapping[str, object],
    classification: str | None,
    stamp: PortableStamp,
) -> PortableReading:
    """What the portable file of *record*, whose body is *puml*, holds beside its picture.

    *statement* is what the diagram's type states its picture draws; None for a view whose stored statements
    are all drawn. *offer* is the reading the type offers, which the file's reader offers as the page does.
    """
    rows = drawn_entities(sources, record, puml)
    scope = held_record_scope(sources.catalogs, record.diagram_type)
    records = drawn_records(sources, record, [str(row["artifact_id"]) for row in rows], scope)
    undirected = frozenset(
        str(item["connection_type"])
        for item in diagram_kind_connection_types(record.diagram_type, sources.catalogs)
        if item.get("symmetric") is True
    )
    parts = (
        stated_parts(
            sources, record, puml, records, statement=statement, diagram_entities=diagram_entities,
            model_element=_element, undirected=undirected,
        )
        if statement is not None
        else _as_stored(sources, record, puml, records, diagram_entities, undirected)
    )
    return PortableReading(
        diagram_id=record.artifact_id,
        diagram_name=record.name,
        diagram_type=record.diagram_type,
        classification=classification,
        stamp=stamp,
        elements=parts.elements,
        relations=parts.relations,
        diagram_entities=parts.diagram_entities,
        reading=served_reading(offer),
    )


def _as_stored(
    sources: PictureSources, record: DiagramRecord, puml: str, records: Mapping[str, EntityRecord],
    diagram_entities: Mapping[str, object], undirected: frozenset[str],
) -> PortableParts:
    return PortableParts(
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
