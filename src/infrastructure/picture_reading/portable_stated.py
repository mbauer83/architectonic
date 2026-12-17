"""What a portable file holds of a diagram whose type states what its picture draws (`PortableContents`).

The type's own items — a lifeline, a step, a classifier — are elements only where the statement names their kind and
the picture draws them. Each carries as attributes only the fields the statement says the picture draws, never a
stored role or rule beside it, and beside them what the diagram page's sidebar shows of it: its status and its
domain, and either the metadata its type declares for it (`exported_metadata`), which the page shows in place of a
body, or its body as the record the page reads it from holds it (`exported_content`). Its name is the label the
picture draws it with. A model element the picture draws is read as on any other view, through the reader's scope.

The relations are the type's own connections of the kinds the statement says are drawn as relations, and the
kinds it draws as an arrow from one element to another, each between the elements its ends are drawn as: an
item bound to a model element (a lifeline representing a component) is drawn as that element.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from src.application._diagram_entity_extraction import HELD_CONNECTION_MARK, diagram_local_to_full
from src.domain.diagrams.diagram_type_config import DiagramTypeUiConfig
from src.domain.diagrams.element_correspondence import element_entity_ids
from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.portable_reading import (
    PortableElement,
    PortableRelation,
    drawn_relation,
    exported_attributes,
    exported_content,
    exported_metadata,
)
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import DiagramRecord, EntityRecord
from src.infrastructure.picture_reading.picture_context import drawn_relations, held_record_scope
from src.infrastructure.picture_reading.sources import PictureSources


@dataclass(frozen=True, slots=True)
class PortableParts:
    """The elements, relations and data a portable file holds beside its picture."""

    elements: tuple[PortableElement, ...]
    relations: tuple[PortableRelation, ...]
    diagram_entities: dict[str, object]


def stated_parts(
    sources: PictureSources, record: DiagramRecord, puml: str, records: Mapping[str, EntityRecord], *,
    statement: PortableContents, diagram_entities: Mapping[str, object],
    model_element: Callable[[EntityRecord], PortableElement], undirected: frozenset[str],
) -> PortableParts:
    """What the file holds of *record*, whose picture *puml* draws *records*, as its type's *statement* allows."""
    full_of = diagram_local_to_full(record, held_record_scope(sources.catalogs, record.diagram_type))
    module = sources.catalogs.diagram_types.find_diagram_type(record.diagram_type)
    ui = module.ui_config if module is not None else DiagramTypeUiConfig(label=record.diagram_type)
    local_of = {full: local for local, full in full_of.items()}
    drawn = statement.drawn_items(diagram_entities)
    elements = {
        element.artifact_id: element
        for rec in records.values()
        if (element := _element(rec, local_of.get(rec.artifact_id), drawn, statement, model_element, ui))
        is not None
    }
    own = [
        drawn_relation(row, directed=str(row["conn_type"]) not in undirected)
        for row in drawn_relations(sources, record, puml, records)
        if HELD_CONNECTION_MARK in str(row["artifact_id"]) and row["conn_type"] in statement.relation_types
        and row["source"] in elements and row["target"] in elements
    ]
    bound = element_entity_ids(record.extra.get("bindings"))

    def drawn_as(local: str) -> PortableElement | None:
        item = drawn.get(local, ("", {}))[1]
        entity = bound.get(local) or item.get("entity_id")
        return elements.get(str(entity)) if entity and str(entity) in elements else elements.get(full_of.get(local, ""))

    arrows = [
        PortableRelation(
            artifact_id=full_of[arrow], source=source.artifact_id, target=target.artifact_id, conn_type=kind,
            directed=True, source_alias=normalize_puml_alias(source.display_alias),
            target_alias=normalize_puml_alias(target.display_alias),
            # An arrow is drawn for an item, not stated as a relation: nothing describes or labels it but the item.
            source_name=source.name, target_name=target.name, content_text="", edge_label_override=None,
        )
        for kind, arrow, sender, receiver in statement.arrow_ends(diagram_entities)
        if arrow in full_of and (source := drawn_as(sender)) is not None and (target := drawn_as(receiver)) is not None
    ]
    return PortableParts(
        elements=tuple(elements.values()), relations=(*own, *arrows),
        diagram_entities=statement.carried(diagram_entities),
    )


def _element(
    rec: EntityRecord, local: str | None, drawn: Mapping[str, tuple[str, Mapping[str, object]]],
    statement: PortableContents, model_element: Callable[[EntityRecord], PortableElement],
    ui: DiagramTypeUiConfig,
) -> PortableElement | None:
    """*rec* as the file lists it: a model element as on any view; the diagram's own only where it is drawn."""
    if local is None:
        return model_element(rec)
    if local not in drawn:
        return None
    kind, item = drawn[local]
    shown = statement.elements[kind].shown
    declared = ui.editable_metadata_of(rec.artifact_type).entity
    return PortableElement(
        artifact_id=rec.artifact_id, name=rec.name, artifact_type=rec.artifact_type, summary="",
        attributes=exported_attributes({name: item[name] for name in sorted(shown) if name in item}),
        display_alias=rec.display_alias, status=rec.status, domain=rec.domain,
        content="" if declared else exported_content(rec.content_text),
        metadata=exported_metadata(((one.field, one.control) for one in declared), item),
    )
