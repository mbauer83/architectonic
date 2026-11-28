"""A canvas save's part commands applied to the composition it states, before the composition is written.

The part commands of a save (`diagram.part.*`, `diagram.subpart.*`) change the diagram's own content: they
are applied in order, each seeing the previous, through the domain's one application of them
(`part_commands.apply_command`), over the content the save states — its `diagram_entities` with their
`_connections`, or the stored diagram's where the save states none. A command the type's rules refuse
stops the save: nothing is written, and the answer names the command, the rule's code, what it is about
and, where that is all it lacks, what to create first or which choices a deletion waits for. A deletion
that leaves loose ends (a step that was not in a plain chain, Q6) holds the save until each has been
connected again by a later command of it. The whole result is then written as any replacement is, so
the write path's delta rule judges it too.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.diagrams.structure.content import (
    DiagramContent,
    diagram_content,
    stored_connections,
    stored_entities,
)
from src.domain.diagrams.structure.deletion import bridged_degree
from src.domain.diagrams.structure.findings import STRUCTURE_CODES
from src.domain.diagrams.structure.part_commands import Applied, StructureRefusal, apply_command
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.infrastructure.diagram_part_wire import PART_COMMANDS
from src.infrastructure.diagram_transport_rows import split_diagram_entities
from src.infrastructure.write.artifact_write.canvas_commands import MODEL_COMMANDS, CanvasCommand
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from src.infrastructure.write.artifact_write.types import WriteResult

_CONNECTIONS = "_connections"


@dataclass(frozen=True)
class PartsApplied:
    """The save's `diagram_entities` after its part commands, and what the author should be told."""

    diagram_entities: dict[str, Any]
    notices: tuple[str, ...]
    #: The steps a deletion left without the flow they had, not connected again by a later command (Q6, AC-26):
    #: the session shows them and may go on; Save waits until there are none.
    loose_ends: tuple[str, ...] = ()


def part_commands_of(commands: Sequence[object]) -> tuple[Any, ...]:
    return tuple(command for command in commands if isinstance(command, PART_COMMANDS))


def model_commands_of(commands: Sequence[object]) -> list[CanvasCommand]:
    return [command for command in commands if isinstance(command, MODEL_COMMANDS)]


def _stated_content(stated: dict[str, Any] | None, stored_path: Path) -> DiagramContent:
    """What the save states, the stored diagram's where it states nothing — the elements and the connections
    each on their own, as the replacement keeps the stored connections of a save that sends none."""
    stored = parse_diagram_file(stored_path).frontmatter
    entities, connections = split_diagram_entities(stated) if stated is not None else (None, None)
    return diagram_content(
        entities if stated is not None else stored.get("diagram-entities"),
        connections if connections is not None else stored.get("connections"),
    )


def applied_parts(
    commands: Sequence[Any], *, stated: dict[str, Any] | None, stored_path: Path, module: DiagramTypeModule,
    artifact_id: str,
) -> PartsApplied | WriteResult:
    """The content after `commands` with the loose ends it leaves, or the refusal of the first the rules refuse (a
    WriteResult that wrote nothing). Loose ends are reported, not refused: that is the save's to do."""
    content = _stated_content(stated, stored_path)
    notices: list[str] = []
    #: Each loose end a deletion left, with how connected it was then: it must gain a flow (Q6).
    loose: dict[str, int] = {}
    for index, wire in enumerate(commands):
        match apply_command(content, module.structure, wire.command(), module.structure_checks()):
            case Applied() as applied:
                content = applied.content
                notices += applied.notices
                loose |= {end: bridged_degree(content, module.structure, end) for end in applied.loose_ends}
            case StructureRefusal() as refusal:
                return _refused(refusal, index, wire.op, stored_path, artifact_id)
    left = tuple(
        end for end, degree in loose.items()
        if content.node(end) is not None and bridged_degree(content, module.structure, end) <= degree
    )
    entities = stored_entities(content)
    return PartsApplied({**entities, _CONNECTIONS: stored_connections(content)}, tuple(notices), left)


def _held_for_loose_ends(
    applied: PartsApplied, commands: Sequence[Any], stored_path: Path, artifact_id: str,
) -> PartsApplied | WriteResult:
    """A save holds while a deletion's loose end is left: nothing is written, and the ends are named."""
    if not applied.loose_ends:
        return applied
    reason = f"a deletion left {', '.join(applied.loose_ends)} unconnected; connect them again before saving"
    refusal = StructureRefusal(STRUCTURE_CODES["deletion"].refusal, reason, applied.loose_ends)
    return _refused(refusal, len(commands) - 1, "diagram.part.remove", stored_path, artifact_id)


def _refused(refusal: StructureRefusal, index: int, op: str, path: Path, artifact_id: str) -> WriteResult:
    details: dict[str, object] = {"subjects": list(refusal.subjects), "command": index, "op": op}
    if refusal.choices:
        details["choices"] = list(refusal.choices)
    if refusal.prerequisite is not None:
        details["prerequisite"] = {
            "kind": refusal.prerequisite.kind, "connection": refusal.prerequisite.connection,
            "reason": refusal.prerequisite.reason,
        }
    return WriteResult(
        wrote=False, path=path, artifact_id=artifact_id, content=None, warnings=[],
        verification={
            "path": str(path), "file_type": "diagram", "valid": False,
            "issues": [{"severity": "error", "code": refusal.code, "message": f"command {index} ({op}): "
                        f"{refusal.reason}", "location": str(path), "details": details}],
        },
    )


def with_parts_applied(
    artifact_id: str, diagram_type: str, commands: Sequence[object], stated: dict[str, Any] | None, *,
    repo: Any, catalogs: RuntimeCatalogs,
) -> PartsApplied | WriteResult | None:
    """A save's `diagram_entities` after its part commands, their refusal, or None where it carries none."""
    parts = part_commands_of(commands)
    if not parts:
        return None
    module = catalogs.diagram_types.find_diagram_type(diagram_type)
    record = repo.get_diagram(artifact_id)
    if module is None or record is None:
        raise ValueError(f"Diagram '{artifact_id}' of type '{diagram_type}' takes no part commands here")
    path = Path(record.path)
    applied = applied_parts(parts, stated=stated, stored_path=path, module=module, artifact_id=artifact_id)
    return _held_for_loose_ends(applied, parts, path, artifact_id) if isinstance(applied, PartsApplied) else applied
