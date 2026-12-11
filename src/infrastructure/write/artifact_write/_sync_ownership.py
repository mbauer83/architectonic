"""Whether a sync may redraw a diagram's body: the ownership question every regenerating write asks.

A sync regenerates the body of a diagram the model reconciles. It used to keep a body only where the diagram
said `manual-layout`, so a body drawn by hand and never marked — a box, a further drawing, a turned picture —
was regenerated and what the hand drew was gone. It now asks `written_by_hand`, as the edit and replacement
paths do, and keeps such a body as written.

What the sync takes out because the model no longer holds it is not the hand's. The body generated now cannot
draw a relation the model has deleted, and places what is left as that model does, so the question is asked of
the body generated before the loss: the relations the diagram recorded and the model no longer holds are drawn
again, as their ids state them. Where elements are gone, the declarations that resolve to nothing are theirs.
Otherwise every deletion would leave every generated picture that drew it kept as drawn.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.artifacts.parsing import standard_alias_of
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.artifact_id import MalformedArtifactIdError, connection_id_as_written, parse_entity_id, stable_id
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord

from ._sync_helpers import LookupStore, infer_entities_from_puml, resolve_connections, resolve_entities
from .coerce import as_optional_str_list
from .parse_existing import ParsedDiagram

if TYPE_CHECKING:
    from src.infrastructure.diagram_body_ownership import HandWrittenBody, ModelNoLongerHolds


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


def _no_longer_held(
    store: LookupStore, ontology: DeclaresElementKinds, *, removed_entity_ids: list[str],
    removed_connection_ids: list[str], unresolved_aliases: list[str],
) -> ModelNoLongerHolds:
    from src.infrastructure.diagram_body_ownership import ModelNoLongerHolds  # noqa: PLC0415 — imports this package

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
    return _no_longer_held(
        store, ontology, removed_entity_ids=removed_entities, removed_connection_ids=removed_connections,
        unresolved_aliases=unresolved)


def kept_by_hand(
    parsed: ParsedDiagram, *, store: LookupStore, repo_root: Path, verifier: ArtifactVerifier,
    removed_entity_ids: list[str], removed_connection_ids: list[str], unresolved_aliases: list[str],
) -> HandWrittenBody | None:
    """Why a sync keeps *parsed*'s body as written, or None where the body is the generator's to redraw.

    *removed_connection_ids* are the relations the diagram records that the model no longer holds; where
    elements are gone too (*removed_entity_ids*), the declarations that resolve to no element
    (*unresolved_aliases*) are theirs."""
    from src.infrastructure.diagram_body_ownership import written_by_hand  # noqa: PLC0415

    gone = _no_longer_held(
        store, verifier.runtime_catalogs.ontology, removed_entity_ids=removed_entity_ids,
        removed_connection_ids=removed_connection_ids, unresolved_aliases=unresolved_aliases)
    return written_by_hand(
        parsed.frontmatter, parsed.puml_body, repo=store, repo_root=repo_root,
        diagram_types=verifier.runtime_catalogs.diagram_types, gone=gone,
    )


def not_redrawn(why: HandWrittenBody) -> str:
    """What a sync answers for a body it kept: that it did not redraw it, and what the hand drew."""
    if why.manual_layout:
        return "manual-layout: body kept verbatim; bindings reconciled only"
    return f"drawn by hand, so not redrawn: {why.listed()}. Body kept verbatim; bindings reconciled only"
