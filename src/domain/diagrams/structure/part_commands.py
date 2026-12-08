"""Applying one part command: the change, then the rules it may not break.

A command is refused for a **contradiction it introduces** — a second lane for one step, a cycle of
generalizations, a create message after the lifeline's first event. A **gap** it leaves (a decision
whose *else* arm is not drawn yet) is allowed, because the next command may fill it; the save that
carries the commands refuses gaps it introduces, as the write path's delta rule (Q3). Content that
already broke a rule before the command keeps breaking it without blame: only the introduced count.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.diagrams.structure._node_commands import Unstated, connect, create, disconnect, edit, move
from src.domain.diagrams.structure._subpart_commands import apply_subpart
from src.domain.diagrams.structure.commands import (
    ConnectParts,
    CreatePart,
    CreateSubpart,
    DisconnectParts,
    EditPart,
    EditSubpart,
    MovePart,
    MoveSubpart,
    PartCommand,
    RemovePart,
    RemoveSubpart,
)
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.diagrams.structure.deletion import Blocked, ResolutionName, consequences
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.findings import STRUCTURE_CODES, StructureFinding, introduced
from src.domain.diagrams.structure.prerequisites import Prerequisite, missing_prerequisite


@dataclass(frozen=True)
class Applied:
    """The content after the command, and what the author should be told."""

    content: DiagramContent
    notices: tuple[str, ...] = ()
    loose_ends: tuple[str, ...] = ()


@dataclass(frozen=True)
class StructureRefusal:
    """Why the command is refused, under which code, and the one thing to create first if that is all."""

    code: str
    reason: str
    subjects: tuple[str, ...]
    prerequisite: Prerequisite | None = None
    #: The answers a deletion waits for, by name — given back as the command's resolution.
    choices: tuple[ResolutionName, ...] = ()


type CommandOutcome = Applied | StructureRefusal


def apply_command(
    content: DiagramContent,
    declaration: StructureDeclaration,
    command: PartCommand,
    module_checks: Mapping[str, ModuleRuleCheck] | None = None,
) -> CommandOutcome:
    if declaration.content_is_projected:
        return StructureRefusal(
            STRUCTURE_CODES["parts"].refusal,
            "The projection determines which parts and connections are drawn. Change the diagram's source "
            "to change its content.",
            (),
        )
    changed = _change(content, declaration, command)
    match changed:
        case StructureRefusal():
            return changed
        case Applied():
            pass
    before = findings(content, declaration, module_checks)
    after = findings(changed.content, declaration, module_checks)
    contradiction = next(
        (finding for finding in introduced(before, after) if finding.refuses and finding.nature == "contradiction"),
        None,
    )
    if contradiction is None:
        return changed
    return _refused(contradiction, content, declaration, command)


def _change(content: DiagramContent, declaration: StructureDeclaration, command: PartCommand) -> CommandOutcome:
    match command:
        case CreatePart():
            return _stated(create(content, command, declaration.kinds))
        case EditPart():
            return _stated(edit(content, command))
        case MovePart():
            return _stated(move(content, command))
        case ConnectParts():
            return _stated(connect(content, command, declaration.connection_types))
        case DisconnectParts():
            return _stated(disconnect(content, command))
        case RemovePart():
            return _removed(content, declaration, command)
        case CreateSubpart() | EditSubpart() | RemoveSubpart() | MoveSubpart():
            subpart = apply_subpart(content, declaration, command)
            if isinstance(subpart[0], DiagramContent):
                return Applied(subpart[0], notices=tuple(str(notice) for notice in subpart[1]))
            return _unstated(subpart)


def _stated(result: DiagramContent | Unstated) -> CommandOutcome:
    return Applied(result) if isinstance(result, DiagramContent) else _unstated(result)


def _unstated(unstated: Unstated) -> StructureRefusal:
    rule, reason, subjects = unstated
    return StructureRefusal(STRUCTURE_CODES[rule].refusal, reason, subjects)


def _removed(content: DiagramContent, declaration: StructureDeclaration, command: RemovePart) -> CommandOutcome:
    outcome = consequences(content, declaration, command.node_id, command.resolution)
    match outcome:
        case Blocked():
            choices = f" (choose: {', '.join(outcome.resolutions)})" if outcome.resolutions else ""
            return StructureRefusal(
                outcome.code, outcome.reason + choices, outcome.holding, choices=outcome.resolutions,
            )
        case _:
            notices = tuple(
                f"removes {', '.join(ids)}" for ids in (outcome.removed[1:],) if ids
            ) + tuple(f"joins its predecessor to its successor through {link}" for link in outcome.joined)
            return Applied(outcome.content, notices=notices, loose_ends=outcome.loose_ends)


def _refused(
    finding: StructureFinding, content: DiagramContent, declaration: StructureDeclaration, command: PartCommand,
) -> StructureRefusal:
    prerequisite = (
        missing_prerequisite(content, declaration, command.kind)
        if isinstance(command, CreatePart) and finding.rule == "placement" else None
    )
    return StructureRefusal(finding.code, finding.message, finding.subjects, prerequisite)
