"""Whether the ontology permits a relationship between two element types, and how its refusal reads.

Asked by the write of a connection, by the verifier of a stored one and by a candidate recording one, so
the three refuse the same pairs in the same words. The rule itself is the connection catalogue's
(`permissible_connection_types`); what is stated here once is the question and the sentence.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class PermitsRelationships(Protocol):
    """The part of the connection catalogue this question reads."""

    def permissible_connection_types(self, source_type: str, target_type: str) -> Sequence[str]: ...


def refusal_sentence(
    connection_type: str, source_type: str, target_type: str, alternatives: Sequence[str], *, note: str = "",
) -> str:
    """The refusal of *connection_type* between the two types, naming what is permitted between them."""
    permitted = ", ".join(alternatives) if alternatives else "none"
    return (
        f"Relationship '{connection_type}' is not permitted from '{source_type}' to '{target_type}'{note}. "
        f"Permitted alternatives: {permitted}."
    )


def unpermitted_relationship(
    connections: PermitsRelationships, connection_type: str, source_type: str, target_type: str, *, note: str = "",
) -> str | None:
    """Why *connection_type* may not run from *source_type* to *target_type*, or None where it may."""
    allowed = connections.permissible_connection_types(source_type, target_type)
    if connection_type in allowed:
        return None
    return refusal_sentence(connection_type, source_type, target_type, allowed, note=note)
