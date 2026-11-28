"""A stored diagram drawn with a canvas session's part commands applied, as Save would apply them, unwritten.

The commands go through `diagram_part_save.applied_parts` — the one application of them a save uses — over the
stored diagram's content; the result is composed and rendered as a preview of a write is (`render_composition`),
and judged by the type's rules, each finding marked where the stored diagram already gave it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.domain.diagrams.structure.content import DiagramContent, diagram_content
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.findings import StructureFinding
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.infrastructure.diagram_composition import DiagramComposition, render_composition
from src.infrastructure.diagram_part_save import PartsApplied, applied_parts
from src.infrastructure.diagram_transport_rows import split_diagram_entities
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file


@dataclass(frozen=True)
class PartsPreview:
    """The previewed content and picture, or the refusal of the first command the rules refuse."""

    diagram_entities: dict[str, Any] | None
    svg: str | None
    warnings: list[str]
    findings: list[dict[str, object]]
    refusal: dict[str, object] | None
    #: The steps a deletion left without their flow, still to be connected again before Save (AC-26).
    loose_ends: list[str]


def _content(diagram_entities: dict[str, Any] | None) -> DiagramContent:
    entities, connections = split_diagram_entities(diagram_entities)
    return diagram_content(entities, connections)


def _finding_rows(
    now: tuple[StructureFinding, ...], before: tuple[StructureFinding, ...],
) -> list[dict[str, object]]:
    stored = {finding.identity for finding in before}
    return [
        {"code": one.code, "severity": one.severity, "subjects": list(one.subjects), "message": one.message,
         "stored": one.identity in stored}
        for one in now
    ]


def _refusal(issue: dict[str, Any]) -> dict[str, object]:
    details: dict[str, Any] = issue.get("details") or {}
    return {"command": int(details.get("command", 0)), "op": str(details.get("op", "")),
            "code": str(issue.get("code", "")), "message": str(issue.get("message", "")),
            "subjects": [str(one) for one in details.get("subjects") or []]}


def previewed_parts(
    commands: Sequence[Any], *, artifact_id: str, stored_path: Path, module: DiagramTypeModule, name: str,
    membership: tuple[list[str], list[str]], repo: Any, repo_root: Path,
) -> PartsPreview:
    """`commands` applied to the stored diagram at `stored_path`, drawn and judged; nothing is written."""
    applied = applied_parts(commands, stated=None, stored_path=stored_path, module=module, artifact_id=artifact_id)
    if not isinstance(applied, PartsApplied):
        issues: list[dict[str, Any]] = (applied.verification or {}).get("issues") or [{}]
        return PartsPreview(None, None, [], [], _refusal(issues[0]), [])
    entity_ids, connection_ids = membership
    composed = render_composition(
        DiagramComposition(diagram_type=str(module.name), name=name, entity_ids=entity_ids,
                           connection_ids=connection_ids, diagram_entities=applied.diagram_entities),
        repo=repo, repo_root=repo_root,
    )
    svg, warnings = render_puml_svg(composed.puml, repo_root, str(module.name))
    stored = parse_diagram_file(stored_path).frontmatter
    checks = module.structure_checks()
    before = findings(diagram_content(stored.get("diagram-entities"), stored.get("connections")), module.structure,
                      checks)
    now = findings(_content(applied.diagram_entities), module.structure, checks)
    return PartsPreview(applied.diagram_entities, svg, [*applied.notices, *warnings], _finding_rows(now, before), None,
                        list(applied.loose_ends))
