"""What must exist before a kind can be created — derived from the declaration, never declared apart.

A placement bound, or any outgoing bound with a minimum of one to a single kind, means that kind must
be on the diagram first: an action needs a lane, a message a lifeline, a note the step it is about.
A part needs its owner, which the subpart commands ask of the node they name.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import StructureDeclaration


@dataclass(frozen=True)
class Prerequisite:
    """A kind that must be on the diagram before another can be created, and through what."""

    kind: str
    connection: str
    reason: str


def prerequisites(declaration: StructureDeclaration, kind: str) -> tuple[Prerequisite, ...]:
    """Everything a node of `kind` needs to exist first, in declaration order."""
    found = (
        Prerequisite(
            kind=bound.ends[0],
            connection=bound.connection,
            reason=f"each {kind} lives in a {bound.ends[0]}" if bound.role == "placement"
            else f"each {kind} connects to a {bound.ends[0]}",
        )
        for bound in declaration.end_bounds_of(kind)
        if bound.direction == "out" and bound.minimum >= 1 and len(bound.ends) == 1
    )
    return tuple(dict.fromkeys(found))


def missing_prerequisite(content: DiagramContent, declaration: StructureDeclaration, kind: str) -> Prerequisite | None:
    """The first prerequisite of `kind` the content has none of."""
    return next((need for need in prerequisites(declaration, kind) if not content.of_kind(need.kind)), None)
