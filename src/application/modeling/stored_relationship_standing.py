"""Whether a stored connection is a direct relationship of the ontology or a derived one.

Every read that answers a connection says so in one field, `relationship_standing`, so a reader of a
relation need not ask the ontology about its two types to learn that it stands for a chain of others.
The verdict is the connection catalogue's own (`relationship_standing`, the classifier the write's
refusal and the verifier's advice ask); what is stated here once is the question a read asks of it:
the two ends as a reader names them — an end at a promoted element's proxy is the element it stands
for — and the answer in the words a row carries.

A connection the catalogue classifies as neither is left unmarked: a relation a diagram type owns is
no relationship of the ontology, and one the ontology refuses is the verifier's to report, as a finding.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Literal

from src.application.modeling.enterprise_reference import EntityLookup, through_proxy
from src.application.read_models import EntityContextConnection
from src.domain.relationships.relationship_standing import RelationshipStanding

#: The field a connection row carries its standing in, on every surface.
RELATIONSHIP_STANDING = "relationship_standing"

StoredStanding = Literal["direct", "derived"]

#: The catalogue's classification of a relationship by its source type, target type and connection type.
StandingOf = Callable[[str, str, str], RelationshipStanding]


def stored_standing(
    standing_of: StandingOf, elements: EntityLookup, source_id: str, target_id: str, conn_type: str
) -> StoredStanding | None:
    """How the ontology regards the stored relationship, or None where it classifies it as neither."""
    source = elements.get_entity(through_proxy(source_id, elements)[0])
    target = elements.get_entity(through_proxy(target_id, elements)[0])
    if source is None or target is None:
        return None
    standing = standing_of(source.artifact_type, target.artifact_type, conn_type).standing
    return None if standing == "not-permitted" else standing


def with_standing(
    rows: Iterable[EntityContextConnection], standing_of: StandingOf, elements: EntityLookup
) -> list[EntityContextConnection]:
    """The connection rows of a context read, each with its standing stated."""
    stated = list(rows)
    for row in stated:
        row["relationship_standing"] = stored_standing(
            standing_of, elements, row["source"], row["target"], row["conn_type"]
        )
    return stated
