"""What a diagram records that the model has since lost, which the ownership question leaves out.

The body generated now cannot draw a relation the model has deleted, so a body that still draws one differs
from it without anyone having drawn by hand. A reconcile states what is gone from what it resolved
(`no_longer_held`); every other write that asks whether a body is drawn by hand reads it off the diagram
(`lost_by_the_model`). Below both `diagram_body_ownership`, which asks the question, and `_sync_ownership`,
which asks it for a sync, so each imports it downward.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from src.application.artifacts.parsing import standard_alias_of
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.domain.artifact_id import MalformedArtifactIdError, connection_id_as_written, parse_entity_id, stable_id
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord

from ._sync_helpers import LookupStore, infer_entities_from_puml, resolve_connections, resolve_entities
from .coerce import as_optional_str_list


@dataclass(frozen=True)
class ModelNoLongerHolds:
    """What a diagram records that the model has since lost, which a reconcile asks the ownership question
    about: the relations it recorded, as their ids state them, and the aliases its body declares for elements
    gone from the model."""

    relations: tuple[ConnectionRecord, ...] = ()
    elements: frozenset[str] = frozenset()
    #: The elements gone from the model whose declaration the body still holds, drawn again as their ids say.
    entities: tuple[EntityRecord, ...] = ()


def _elements_gone(
    removed_entity_ids: list[str], unresolved_aliases: list[str], ontology: DeclaresElementKinds,
) -> tuple[EntityRecord, ...]:
    """Each element the diagram recorded that the model no longer holds and its body still declares, as its id
    states it. Its record is gone, and with it the alias it stated, so it is matched to the declaration under
    the alias the product gives an element when it is created; one declared otherwise is not drawn again."""
    declared = {normalize_puml_alias(alias) for alias in unresolved_aliases}
    found: list[EntityRecord] = []
    for removed in removed_entity_ids:
        alias = normalize_puml_alias(standard_alias_of(removed))
        try:
            kind = ontology.entity_type_prefixes().get(parse_entity_id(removed).prefix)
        except MalformedArtifactIdError:
            continue
        if alias in declared and kind:
            hierarchy = ontology.all_entity_types()[kind].hierarchy
            found.append(EntityRecord(
                artifact_id=removed, artifact_type=kind, name=alias, version="", status="", domain=hierarchy[0],
                subdomain="", path=Path(), keywords=(), extra={}, content_text="", display_blocks={},
                display_label=alias, display_alias=alias,
            ))
    return tuple(found)


def _relations_gone(
    store: LookupStore, removed_connection_ids: list[str], elements: tuple[EntityRecord, ...],
) -> tuple[ConnectionRecord, ...]:
    """Each relation the diagram recorded that the model no longer holds, as its id states it, between its two
    elements as the model holds them, or as they are drawn again (*elements*)."""
    gone = {stable_id(record.artifact_id): record for record in elements}
    found: list[ConnectionRecord] = []
    for removed in removed_connection_ids:
        try:
            source, target, kind = connection_id_as_written(removed)
        except MalformedArtifactIdError:
            continue
        ends = (store.get_entity(source) or gone.get(stable_id(source)),
                store.get_entity(target) or gone.get(stable_id(target)))
        if ends[0] is not None and ends[1] is not None:
            found.append(ConnectionRecord(
                artifact_id=removed, source=ends[0].artifact_id, target=ends[1].artifact_id, conn_type=kind,
                version="", status="", path=Path(), extra={}, content_text="",
            ))
    return tuple(found)


def no_longer_held(
    store: LookupStore, ontology: DeclaresElementKinds, *, removed_entity_ids: list[str],
    removed_connection_ids: list[str], unresolved_aliases: list[str],
) -> ModelNoLongerHolds:
    entities = _elements_gone(removed_entity_ids, unresolved_aliases, ontology)
    return ModelNoLongerHolds(
        relations=_relations_gone(store, removed_connection_ids, entities),
        elements=frozenset(unresolved_aliases) if removed_entity_ids else frozenset(),
        entities=entities,
    )


def lost_by_the_model(
    frontmatter: Mapping[str, object], body: str, *, store: LookupStore, ontology: DeclaresElementKinds,
) -> ModelNoLongerHolds:
    """What the diagram stating *frontmatter* over *body* records that the model no longer holds: the
    relations and elements on its lists that resolve to nothing, and the declarations that are theirs.

    For every write that asks whether a body is drawn by hand and is not itself a reconcile: a relation the
    model has deleted is still drawn by the body that recorded it, and read as the hand's it refused the next
    edit of a diagram nobody had drawn by hand.
    """
    _held, removed_entities = resolve_entities(as_optional_str_list(frontmatter.get("entity-ids-used")) or [], store)
    _kept, removed_connections = resolve_connections(
        as_optional_str_list(frontmatter.get("connection-ids-used")) or [], store)
    _drawn, unresolved = infer_entities_from_puml(body, store)
    return no_longer_held(
        store, ontology, removed_entity_ids=removed_entities, removed_connection_ids=removed_connections,
        unresolved_aliases=unresolved)
