"""Where a list of relationships stands in the ontology: each a source type, a connection type, a target type.

The question an author asks before recording several relationships at once, answered for all of them
in one read. Each is judged by the connection catalogue's own classifier (`relationship_standing`) and
by what a model may store (`permissible_connection_types`) — the two the write of a connection asks —
so a relationship answered `permitted` here is one the write accepts, and one answered `refused` is
refused there in the sentence `relationship_refusal` owns.

A standing is one of four words:

* `permitted` — a direct relationship of the ontology;
* `derived-storable` — derived from a chain of direct relationships, and one a model may store;
* `derived` — derived, and not stored: a diagram may draw it, the model holds the direct relationships;
* `refused` — the ontology has no such relationship between the two types.

A relationship a model may not store names what it may store between the two types instead
(`permitted`), and a derived one the routes it follows from, as many as a refusal names.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Literal, NamedTuple

from src.application.modeling.relationship_refusal import ROUTES_NAMED, PermitsRelationships
from src.domain.ontology_representation.type_words import TYPE_IDS

CheckedStanding = Literal["permitted", "derived-storable", "derived", "refused"]


class Relationship(NamedTuple):
    """One relationship asked about, by its types."""

    source_type: str
    connection_type: str
    target_type: str


def relationship_checks(
    connections: PermitsRelationships,
    entity_types: Collection[str],
    connection_types: Collection[str],
    asked: Sequence[Relationship],
) -> list[dict[str, object]]:
    """Each of *asked* with its standing, in the order asked. A name that is no type is said to be
    `unknown` rather than left to read as a rule of the ontology."""
    return [_checked(connections, entity_types, connection_types, one) for one in asked]


def _checked(
    connections: PermitsRelationships,
    entity_types: Collection[str],
    connection_types: Collection[str],
    asked: Relationship,
) -> dict[str, object]:
    answer: dict[str, object] = asked._asdict()
    unknown = [name for name in (asked.source_type, asked.target_type) if name not in entity_types]
    if asked.connection_type not in connection_types:
        unknown.append(asked.connection_type)
    if unknown:
        return {**answer, "standing": "refused", "unknown": unknown}
    judged = connections.relationship_standing(asked.source_type, asked.target_type, asked.connection_type)
    standing: CheckedStanding = (
        "permitted" if judged.standing == "direct"
        else "refused" if not judged.derived
        else "derived-storable" if judged.storable else "derived"
    )
    answer["standing"] = standing
    if judged.routes:
        answer["routes"] = [route.reads(TYPE_IDS) for route in judged.routes[:ROUTES_NAMED]]
        if (more := len(judged.routes) - ROUTES_NAMED) > 0:
            answer["more_routes"] = more
    if not judged.storable:
        answer["permitted"] = list(connections.permissible_connection_types(asked.source_type, asked.target_type))
    return answer
