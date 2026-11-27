"""What must exist before a kind can be created — derived from the declaration, never declared apart.

A placement bound or a span bound with a minimum of one means the far end must be on the diagram
first: an action needs a lane, a note the step it is about, a partition a step to group. So does any
other outgoing bound with a minimum of one to a single kind (a message's lifeline). A bound to a class
of kinds (`@step`) is met by any of them. A part needs its owner, which the subpart commands ask of
the node they name.

A field states the same need where it names nodes rather than connecting to them: a reference with a
minimum of one (a note names the lifelines it sits against) and a span over a kind (a fragment groups
messages, a box frames lifelines) cannot be satisfied until a node of that kind is there.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import EndBound, Reference, Span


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


def _through_connections(declaration: StructureDeclaration, kind: str) -> tuple[Prerequisite, ...]:
    return tuple(
        Prerequisite(kind=bound.ends[0], connection=bound.connection, reason=_reason(kind, bound), met_by=bound.ends)
        for bound in declaration.end_bounds_of(kind)
        if _is_prerequisite(bound)
    )


def _through_fields(declaration: StructureDeclaration, kind: str) -> tuple[Prerequisite, ...]:
    """What `kind`'s own fields must name: a required reference's target, a span's spanned kind. Each names its
    field where a connection-borne need names its connection."""
    named = tuple(
        Prerequisite(kind=ref.to[0], connection=ref.path, reason=f"each {kind} names a {'/'.join(ref.to)}",
                     met_by=ref.to)
        for ref in declaration.of_type(Reference)
        if ref.kind == kind and ref.minimum >= 1 and ref.to
    )
    spanned = tuple(
        Prerequisite(kind=span.over, connection=span.start, reason=f"each {kind} spans a {span.over}",
                     met_by=(span.over,))
        for span in declaration.of_type(Span)
        if span.kind == kind
    )
    return (*named, *spanned)


def prerequisites(declaration: StructureDeclaration, kind: str) -> tuple[Prerequisite, ...]:
    """Everything a node of `kind` needs to exist first, in declaration order: what it connects to, then what its
    fields name."""
    return tuple(dict.fromkeys((*_through_connections(declaration, kind), *_through_fields(declaration, kind))))


def missing_prerequisite(content: DiagramContent, declaration: StructureDeclaration, kind: str) -> Prerequisite | None:
    """The first prerequisite of `kind` the content has none of."""
    return next((need for need in prerequisites(declaration, kind) if not need.is_met(content)), None)
