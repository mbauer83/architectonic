"""What a portable file of a stored diagram holds beside its picture, read the way the diagram's editor reads it.

The elements are the ones the picture draws, resolved through the repository the transport hands in — the
reader's own view of it — so an element the reader may not read is not listed, and its name, summary and
attributes are not added to what the picture already shows. The relations are the ones the picture draws
(`picture_context.drawn_relations`), each with whether its type has a direction, from the diagram type's
connection catalogue, which is where the live reader learns it too.

A diagram whose type states what its picture draws (`PortableContents`) is read through that statement
(`portable_stated`): its own items leave only where drawn, with only what is drawn of them, and its data
carries only what the reader finds them in the picture by.

What a drawn element is bound to (`bindings:`) is read through the module that owns that block, and each
bound element through the same repository, so a binding to one the reader may not read leaves nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from src.application.artifacts.parsing import parse_entity_content_sections
from src.application.modeling.diagram_kind_palette import diagram_kind_connection_types
from src.domain.diagrams.element_correspondence import element_correspondences
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.portable_reading import (
    PortableCorrespondence,
    PortableElement,
    PortableReading,
    PortableStamp,
    drawn_relation,
    exported_attributes,
    exported_content,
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
        elements=_with_correspondences(sources, record, parts.elements),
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
            drawn_relation(row, directed=str(row["conn_type"]) not in undirected)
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
        status=rec.status,
        domain=rec.domain,
        content=exported_content(rec.content_text),
    )


def _with_correspondences(
    sources: PictureSources, record: DiagramRecord, elements: tuple[PortableElement, ...],
) -> tuple[PortableElement, ...]:
    """*elements*, each with what *record* binds it to and the reader may read, as `_element` describes it."""
    declared = element_correspondences(record.extra.get("bindings"))

    def bound(element: PortableElement) -> tuple[PortableCorrespondence, ...]:
        return tuple(
            PortableCorrespondence(kind=item.correspondence_kind, element=_element(rec))
            for item in declared.get(element.display_alias, ())
            if (rec := sources.repo.get_entity(item.entity_id)) is not None
        )

    return tuple(replace(element, correspondences=bound(element)) for element in elements)
