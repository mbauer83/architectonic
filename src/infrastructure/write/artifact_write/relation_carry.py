"""Carrying chosen relations from one version of a relations file into another, leaving the others as they are.

A relation's stored form is one section of its source's `.outgoing.md`, which it shares with relations a
reviewer may not have chosen. So an accepted relation cannot be taken as a file: the file on `main` keeps its
other sections, and the chosen relation's section becomes what the proposed file says — or goes, where the
proposal removed it. Read and written with the write path's own reader and formatter (`parse_outgoing_file`,
`format_outgoing_markdown`), which every connection edit rewrites a file through, so the section is carried
whole: its multiplicities, associations and metadata included.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.artifact_write_formatting import format_outgoing_markdown
from src.domain.artifact_id import parse_connection_id, stable_id
from src.infrastructure.write.artifact_write.boundary import modification_stamp
from src.infrastructure.write.artifact_write.parse_existing import ParsedOutgoing, parse_outgoing_file
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file


@dataclass(frozen=True, slots=True)
class CarriedRelation:
    """A relation by its index id, and the section the proposal gives it (None: the proposal removed it)."""

    connection_id: str
    proposed: dict[str, object] | None


def proposed_sections(proposed_file: Path | None, connection_ids: Iterable[str]) -> tuple[CarriedRelation, ...]:
    """What the proposed relations file says of each relation named, read through the write path's reader."""
    sections = parse_outgoing_file(proposed_file).connections if proposed_file and proposed_file.is_file() else []
    return tuple(
        CarriedRelation(connection_id, next((dict(one) for one in sections if _is(one, connection_id)), None))
        for connection_id in connection_ids
    )


def carry_relations(target_file: Path, *, source_entity: str, carried: Iterable[CarriedRelation]) -> None:
    """Rewrite `target_file` so each carried relation's section is the proposed one, every other section as
    it was; remove the file where no section is left."""
    existing = parse_outgoing_file(target_file) if target_file.is_file() else None
    sections = list(existing.connections) if existing is not None else []
    for relation in carried:
        position = next((i for i, one in enumerate(sections) if _is(one, relation.connection_id)), None)
        match relation.proposed, position:
            case None, None:
                pass
            case None, int(at):
                del sections[at]
            case dict(section), None:
                sections.append(section)
            case dict(section), int(at):
                sections[at] = section
    if not sections:
        remove_file(target_file, missing_ok=True)
        return
    write_file(target_file, _formatted(existing, source_entity, sections))


def _formatted(existing: ParsedOutgoing | None, source_entity: str, sections: list[dict[str, object]]) -> str:
    frontmatter = existing.frontmatter if existing is not None else {}
    return format_outgoing_markdown(
        source_entity=source_entity,
        version=str(frontmatter.get("version", "0.1.0")),
        status=str(frontmatter.get("status", "draft")),
        last_updated=modification_stamp(),
        connections=sections,
    )


def _is(section: dict[str, object], connection_id: str) -> bool:
    """Whether a section is the relation `connection_id` names: the same type to the same target."""
    key = parse_connection_id(connection_id)
    target = stable_id(str(section.get("target_entity", "")))
    return section.get("connection_type") == key.type and target == key.tgt_short
