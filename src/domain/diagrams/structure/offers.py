"""Whether a command is offered here and now — enabled, or disabled with the reason and the one fix.

The canvas asks this for every palette entry, menu entry, drop target and connect target, so what
it offers is exactly what the part command would accept (plan §3.3): an offer is the command applied
and its outcome read. A palette entry for a kind whose prerequisite is missing is shown disabled with
*Add a lane first* — never hidden, so the author learns the order.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure.commands import CreatePart, PartCommand
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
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
