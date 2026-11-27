"""What must exist before a kind can be created — derived from the declaration, never declared apart.

A placement bound or a span bound with a minimum of one means the far end must be on the diagram
first: an action needs a lane, a note the step it is about, a partition a step to group. So does any
other outgoing bound with a minimum of one to a single kind (a message's lifeline). A bound to a class
of kinds (`@step`) is met by any of them. A part needs its owner, which the subpart commands ask of
the node they name.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import EndBound


@dataclass(frozen=True)
class Prerequisite:
    """A kind that must be on the diagram before another can be created, and through what.

    `kind` is the one the fix creates; `met_by` every kind whose presence already satisfies it.
    """

    kind: str
    connection: str
    reason: str
    met_by: tuple[str, ...] = ()

    def is_met(self, content: DiagramContent) -> bool:
        return any(content.of_kind(kind) for kind in (self.met_by or (self.kind,)))


def _is_prerequisite(bound: EndBound) -> bool:
    if bound.direction != "out" or bound.minimum < 1 or not bound.ends:
        return False
    return bound.role in ("placement", "span") or len(bound.ends) == 1


def _reason(kind: str, bound: EndBound) -> str:
    far = bound.ends[0] if len(bound.ends) == 1 else "/".join(bound.ends)
    match bound.role:
        case "placement":
            return f"each {kind} lives in a {far}"
        case "span":
            return f"each {kind} groups a {far}"
        case None:
            return f"each {kind} connects to a {far}"


def prerequisites(declaration: StructureDeclaration, kind: str) -> tuple[Prerequisite, ...]:
    """Everything a node of `kind` needs to exist first, in declaration order."""
    found = (
        Prerequisite(kind=bound.ends[0], connection=bound.connection, reason=_reason(kind, bound), met_by=bound.ends)
        for bound in declaration.end_bounds_of(kind)
        if _is_prerequisite(bound)
    )
    return tuple(dict.fromkeys(found))


def missing_prerequisite(content: DiagramContent, declaration: StructureDeclaration, kind: str) -> Prerequisite | None:
    """The first prerequisite of `kind` the content has none of."""
    return next((need for need in prerequisites(declaration, kind) if not need.is_met(content)), None)
