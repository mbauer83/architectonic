"""Whether a command is offered here and now — enabled, or disabled with the reason and the one fix.

The canvas asks this for every palette entry, menu entry, drop target and connect target, so what
it offers is exactly what the part command would accept (plan §3.3): an offer is the command applied
and its outcome read. A palette entry for a kind whose prerequisite is missing is shown disabled with
*Add a lane first* — never hidden, so the author learns the order.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure.commands import CreatePart, EndLink, PartCommand
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.diagrams.structure.facets import EndBound
from src.domain.diagrams.structure.findings import STRUCTURE_CODES
from src.domain.diagrams.structure.part_commands import Applied, StructureRefusal, apply_command
from src.domain.diagrams.structure.prerequisites import Prerequisite, missing_prerequisite


@dataclass(frozen=True)
class Enabled:
    """The command may be given."""


@dataclass(frozen=True)
class Disabled:
    """The command would be refused: why, under which code, and what to create first if that is all."""

    reason: str
    code: str
    prerequisite: Prerequisite | None = None


type Offer = Enabled | Disabled


def palette_offer(content: DiagramContent, declaration: StructureDeclaration, kind: str) -> Offer:
    """Whether a node of `kind` can be created anywhere yet — the palette's question, asked before a place is."""
    if kind not in declaration.kinds:
        return Disabled(f"this diagram type has no '{kind}'", STRUCTURE_CODES["kind-cardinality"].refusal)
    need = missing_prerequisite(content, declaration, kind)
    if need is None:
        return Enabled()
    return Disabled(need.reason, STRUCTURE_CODES["placement"].refusal, need)


def offer(
    content: DiagramContent,
    declaration: StructureDeclaration,
    command: PartCommand,
    module_checks: Mapping[str, ModuleRuleCheck] | None = None,
) -> Offer:
    """Whether `command`, with its place and ends stated, is accepted on `content`."""
    if isinstance(command, CreatePart) and not command.ends:
        palette = palette_offer(content, declaration, command.kind)
        if isinstance(palette, Disabled):
            return palette
    match apply_command(content, declaration, command, module_checks):
        case Applied():
            return Enabled()
        case StructureRefusal(code=code, reason=reason, prerequisite=prerequisite):
            return Disabled(reason, code, prerequisite)


def _placement(declaration: StructureDeclaration, kind: str) -> tuple[EndBound, ...]:
    return tuple(
        bound for bound in declaration.end_bounds_of(kind) if bound.role == "placement" and bound.direction == "out"
    )


def placed_in(declaration: StructureDeclaration, container_kind: str | None) -> tuple[str, ...]:
    """The kinds a node may be created in: inside a node of `container_kind` (a placement bound ends there), or,
    with none, on the paper itself (no placement bound requires a container). Sorted, as the menu lists them."""
    if container_kind is None:
        return tuple(sorted(
            kind for kind in declaration.kinds
            if not any(bound.minimum >= 1 for bound in _placement(declaration, kind))
        ))
    return tuple(sorted(
        kind for kind in declaration.kinds
        if any(container_kind in bound.ends for bound in _placement(declaration, kind))
    ))


def placement_offers(
    content: DiagramContent, declaration: StructureDeclaration, container: str | None,
    module_checks: Mapping[str, ModuleRuleCheck] | None = None,
) -> tuple[str, ...]:
    """The kinds the add menu offers at a place — on the paper, or inside the node `container` — each one a create
    the part command would accept there, placed there through every placement it may have there (plan §3.3;
    owner 2026-11-27: only what is valid there is listed).

    The canvas's TypeScript evaluator (`structureOffers.ts`) answers the same question from the served declaration;
    `tests/fixtures/structure_offers.json` holds the two equal.
    """
    container_kind = content.kind_of(container) if container is not None else None
    if container is not None and container_kind is None:
        return ()

    def command(kind: str) -> CreatePart:
        """A node of `kind` placed in `container` through every placement it may have there — a message both of
        whose ends are the lifeline asked about (a self message) is the least a message from it can be."""
        ends = tuple(
            EndLink(bound.connection, place, f"{_NEW}-{bound.connection}")
            for bound in _placement(declaration, kind) for place in (container,)
            if place is not None and container_kind in bound.ends
        )
        return CreatePart(node_id=_NEW, kind=kind, ends=ends)

    return tuple(
        kind for kind in placed_in(declaration, container_kind)
        if isinstance(offer(content, declaration, command(kind), module_checks), Enabled)
    )


#: The id a would-be node is asked about under: no stored id is this.
_NEW = "offered:new"
