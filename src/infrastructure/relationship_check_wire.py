"""One relationship to check, as a caller names it — the same on the MCP mount and on REST.

Both surfaces ask `relationship_check.relationship_checks`; this is the one spelling of what they
hand it, so neither surface can accept a relationship the other refuses.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict, Field

from src.application.modeling.relationship_check import Relationship

#: How many relationships one check answers. A bound so that a request is a question, not a workload:
#: every answer names routes, and the classifier computes them per relationship.
RELATIONSHIPS_PER_CHECK = 200


class CheckedRelationship(BaseModel):
    """One relationship to check, by its types."""

    model_config = ConfigDict(extra="forbid")

    source_type: str = Field(min_length=1, description="The entity type it runs from.")
    connection_type: str = Field(min_length=1, description="The connection type, e.g. archimate-serving.")
    target_type: str = Field(min_length=1, description="The entity type it runs to.")


def asked(relationships: Iterable[CheckedRelationship]) -> list[Relationship]:
    """*relationships* as the check reads them, in the order given."""
    return [Relationship(one.source_type, one.connection_type, one.target_type) for one in relationships]
