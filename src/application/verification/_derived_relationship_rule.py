"""A127 — a stored relationship the ontology derives rather than states directly (advice).

A derived relationship stands for a chain of direct ones with the elements in between left out. An
ontology may let a model store it, and then it is right as it stands — so this is advice, never a
finding that fails a write. What the advice adds is what the reader of the relationship cannot see:
that it is derived, which direct relationships it follows from, and whether the model holds one of
those chains between the same two elements. Where it does, the stored relationship repeats what the
model already says.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Literal, Protocol

from src.application.modeling.relationship_refusal import PermitsRelationships, routes_named
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.type_words import TypeWords
from src.domain.relationships.relationship_standing import DirectRoute
from src.domain.verification_advice import (
    ACCEPTED_ADVICE_KEY,
    acceptance_for,
    accepted_advice_from_frontmatter,
    advice_issue,
)
from src.domain.verification_findings import Issue

CODE = "A127"


class RelationGraph(Protocol):
    """What the rule reads of the model: an element, and the relationships at it."""

    def get_entity(self, artifact_id: str) -> EntityRecord | None: ...

    def find_connections_for(
        self, entity_id: str, *, direction: Literal["any", "outbound", "inbound"] = "any", conn_type: str | None = None
    ) -> Sequence[ConnectionRecord]: ...


def modelled_route(
    routes: Iterable[DirectRoute], graph: RelationGraph, source_id: str, target_id: str
) -> DirectRoute | None:
    """The first of *routes* the model holds between the two elements, relationship by relationship."""
    return next((route for route in routes if _is_modelled(route, graph, source_id, target_id)), None)


def _is_modelled(route: DirectRoute, graph: RelationGraph, source_id: str, target_id: str) -> bool:
    reached = {source_id}
    for leg in route.legs:
        following: set[str] = set()
        for element in reached:
            kind = _type_of(graph, element)
            if kind == leg.source_type:
                outbound = graph.find_connections_for(element, direction="outbound", conn_type=leg.connection_type)
                following.update(c.target for c in outbound if _type_of(graph, c.target) == leg.target_type)
            if kind == leg.target_type:
                inbound = graph.find_connections_for(element, direction="inbound", conn_type=leg.connection_type)
                following.update(c.source for c in inbound if _type_of(graph, c.source) == leg.source_type)
        reached = following
    return target_id in reached


def _type_of(graph: RelationGraph, artifact_id: str) -> str | None:
    record = graph.get_entity(artifact_id)
    return record.artifact_type if record is not None else None


def derived_relationship_advice(
    connections: PermitsRelationships,
    graph: RelationGraph,
    *,
    source_id: str,
    target_id: str,
    conn_type: str,
    location: str,
    words: TypeWords,
) -> Issue | None:
    """A127 about one stored relationship, or None where it is direct or its source acknowledged A127.

    The message names the relationship and the routes it stands for in *words* — the ontology's, so the
    sentence reads as the entity page's own lines do; `details.relationship` keeps the type ids as data.
    """
    source, target = graph.get_entity(source_id), graph.get_entity(target_id)
    if source is None or target is None:
        return None
    standing = connections.relationship_standing(source.artifact_type, target.artifact_type, conn_type)
    accepted = accepted_advice_from_frontmatter(source.extra.get(ACCEPTED_ADVICE_KEY))
    if not standing.derived or acceptance_for(CODE, accepted) is not None:
        return None
    held = modelled_route(standing.routes, graph, source_id, target_id)
    reading = relationship_reading(conn_type, source.artifact_type, target, standing.routes, held)
    said = f"{words.relation(conn_type)} from '{source.name}' to '{target.name}' is a derived relationship"
    if held is not None:
        message = (
            f"{said}, and the model also holds what it follows from ({held.reads(words)}): the stored "
            "relationship repeats that and could be removed."
        )
    elif standing.routes:
        message = (
            f"{said}: it stands for {routes_named(standing.routes, words)}. The model holds none of these between "
            "the two elements, so the stored relationship is all that says so."
        )
    else:
        message = f"{said} that the ontology lets a model store; its derivation rules name no route for it."
    return advice_issue(
        CODE, message, location=location, artifact_id=source.artifact_id, name=source.name, status=source.status,
        parts=(target_id,), relationship=reading,
    )


def relationship_reading(
    conn_type: str, source_type: str, target: EntityRecord, routes: Sequence[DirectRoute], held: DirectRoute | None
) -> dict[str, object]:
    """The derived relationship as data: its type, its other end, and each route walked from its source.

    What a surface needs to say the advice in its own words — the relation and the element it reaches,
    and what it stands for as a chain of steps — without reading the prose message back. Where the model
    holds one of the routes, `held` is true and that route is the only one given: it is the one the stored
    relationship repeats.
    """
    return {
        "connection_type": conn_type,
        "other_end": {"artifact_id": target.artifact_id, "name": target.name},
        "held": held is not None,
        "routes": [
            [
                {"connection_type": step.connection_type, "reaches": step.reaches, "forward": step.forward}
                for step in route.walked_from(source_type)
            ]
            for route in ((held,) if held is not None else routes)
        ],
    }
