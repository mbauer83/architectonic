"""Whether the ontology permits a relationship between two element types, and how its refusal reads.

Asked by the write of a connection, by the verifier of a stored one and by a candidate recording one, so
the three refuse the same pairs in the same words. The rule itself is the connection catalogue's
(`permissible_connection_types` for what a model may store, `relationship_standing` for whether a
relationship is direct or derived); what is stated here once is the question and the sentence.

A relationship that is refused may still be one the ontology derives: it follows from a chain of direct
relationships. The refusal then names those chains — as a set, because there are usually several and
none is "the" one — and says where such a relationship may be shown.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol

from src.domain.ontology_representation.type_words import TYPE_IDS, TypeWords
from src.domain.relationships.relationship_standing import DirectRoute, RelationshipStanding

#: How many of a derived relationship's routes a sentence names before it counts the rest.
ROUTES_NAMED = 3


class PermitsRelationships(Protocol):
    """The part of the connection catalogue this question reads."""

    def permissible_connection_types(self, source_type: str, target_type: str) -> Sequence[str]: ...

    def relationship_standing(
        self, source_type: str, target_type: str, conn_type: str
    ) -> RelationshipStanding: ...


def routes_named(routes: Sequence[DirectRoute], words: TypeWords) -> str:
    """The routes as a set in one phrase: each a chain of direct relationships, alternatives apart, each type
    named in *words*."""
    named = "; or ".join(route.reads(words) for route in routes[:ROUTES_NAMED])
    more = len(routes) - ROUTES_NAMED
    return f"{named}; and {more} more" if more > 0 else named


def refusal_sentence(
    connection_type: str,
    source_type: str,
    target_type: str,
    alternatives: Sequence[str],
    *,
    note: str = "",
    routes: Sequence[DirectRoute] = (),
) -> str:
    """The refusal of *connection_type* between the two types, naming what is permitted between them.

    With *routes*, the relationship is a derived one the model may not store: the sentence names the
    direct relationships it follows from and says a diagram may draw it.
    """
    permitted = ", ".join(alternatives) if alternatives else "none"
    refused = (
        f"Relationship '{connection_type}' is not permitted from '{source_type}' to '{target_type}'{note}. "
        f"Permitted alternatives: {permitted}."
    )
    if not routes:
        return refused
    return (
        f"{refused} It is a derived relationship, which the model does not store: it follows from "
        f"{routes_named(routes, TYPE_IDS)}. Model the direct relationships; a diagram may draw the derived one."
    )


def unpermitted_relationship(
    connections: PermitsRelationships, connection_type: str, source_type: str, target_type: str, *, note: str = "",
) -> str | None:
    """Why *connection_type* may not run from *source_type* to *target_type*, or None where it may."""
    allowed = connections.permissible_connection_types(source_type, target_type)
    if connection_type in allowed:
        return None
    routes = connections.relationship_standing(source_type, target_type, connection_type).routes
    return refusal_sentence(connection_type, source_type, target_type, allowed, note=note, routes=routes)


def pair_derivation(
    connections: PermitsRelationships, connection_types: Iterable[str], source_type: str, target_type: str
) -> dict[str, object]:
    """Which of *connection_types* hold directly from *source_type* to *target_type*, and which are derived.

    Each derived one says whether a model may store it and names the direct relationships it follows
    from. A type that is neither is left out: the ontology permits it nowhere between the two.
    """
    standings = {
        name: connections.relationship_standing(source_type, target_type, name) for name in sorted(connection_types)
    }
    return {
        "direct": [name for name, standing in standings.items() if standing.standing == "direct"],
        "derived": [
            {
                "connection_type": name,
                "storable": standing.storable,
                "routes": [route.reads(TYPE_IDS) for route in standing.routes],
            }
            for name, standing in standings.items()
            if standing.derived
        ],
    }
