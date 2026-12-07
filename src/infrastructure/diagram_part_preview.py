"""A stored diagram drawn with a canvas session's part commands applied, as Save would apply them, unwritten.

The commands go through `diagram_part_save.applied_parts` — the one application of them a save uses — over the
stored diagram's content; the result is composed and rendered as a preview of a write is (`render_composition`),
drawn from the layout Save would store where the type is laid out on the canvas (`session_picture`), and judged by
the type's rules, each finding marked where the stored diagram already gave it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.domain.diagrams.structure.content import DiagramContent, diagram_content
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.findings import StructureFinding
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.infrastructure.diagram_composition import DiagramComposition, render_composition
from src.infrastructure.diagram_layout_reconciliation import LayoutChange
from src.infrastructure.diagram_part_save import PartsApplied, applied_parts
from src.infrastructure.diagram_transport_rows import split_diagram_entities
from src.infrastructure.session_picture import LayoutBreach, drawn_with_layout
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

if TYPE_CHECKING:
    from src.application.runtime_catalogs import RuntimeCatalogs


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
    #: Each candidate step judged on top of the session: refused, or the findings it would add (AC-17).
    judged: list[dict[str, object]]
    #: Whether the picture is drawn from a layout — what Save would store — rather than PlantUML's arrangement.
    laid_out: bool
    #: Where the picture breaks a layout rule, on a type laid out on the canvas (*Check layout*, CC-L3).
    layout_breaches: list[LayoutBreach]
    #: Each line as drawn, with the route its layout states, on a type laid out on the canvas (DT-28).
    drawn_lines: list[dict[str, object]]


@dataclass(frozen=True)
class PartsCandidate:
    """A step the session might take next, judged before it is chosen: the key its answer is returned under."""

    key: str
    commands: Sequence[Any]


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


def _judged(
    candidate: PartsCandidate, commands: Sequence[Any], now: tuple[StructureFinding, ...], *, stored_path: Path,
    module: DiagramTypeModule, artifact_id: str,
) -> dict[str, object]:
    """`candidate` taken after the session's `commands`: refused, or the findings it adds to `now` — a module rule's
    W049 for a target that would make a loop the drawing cannot express (AC-17), judged as Save would judge it."""
    applied = applied_parts([*commands, *candidate.commands], stated=None, stored_path=stored_path, module=module,
                            artifact_id=artifact_id)
    if not isinstance(applied, PartsApplied):
        return {"key": candidate.key, "refused": True, "findings": []}
    had = {finding.identity for finding in now}
    after = findings(_content(applied.diagram_entities), module.structure, module.structure_checks())
    return {"key": candidate.key, "refused": False,
            "findings": _finding_rows(tuple(one for one in after if one.identity not in had), ())}


def previewed_parts(
    commands: Sequence[Any], *, artifact_id: str, stored_path: Path, module: DiagramTypeModule, name: str,
    membership: tuple[list[str], list[str]], repo: Any, repo_root: Path, catalogs: RuntimeCatalogs,
    candidates: Sequence[PartsCandidate] = (), layout: LayoutChange | None = None,
) -> PartsPreview:
    """`commands` applied to the stored diagram at `stored_path`, drawn and judged; nothing is written."""
    applied = applied_parts(commands, stated=None, stored_path=stored_path, module=module, artifact_id=artifact_id)
    if not isinstance(applied, PartsApplied):
        issues: list[dict[str, Any]] = (applied.verification or {}).get("issues") or [{}]
        return PartsPreview(None, None, [], [], _refusal(issues[0]), [], [], False, [], [])
    entity_ids, connection_ids = membership
    body = DiagramComposition(diagram_type=str(module.name), name=name, entity_ids=entity_ids,
                              connection_ids=connection_ids, diagram_entities=applied.diagram_entities)
    composed = render_composition(body, repo=repo, repo_root=repo_root)
    stored = parse_diagram_file(stored_path).frontmatter
    # A type laid out on the canvas is drawn from the layout Save would store, the session's changes or none.
    change = (layout or LayoutChange({})) if module.arranges_on_canvas else None
    drawn = drawn_with_layout(
        stored, composed.statements(body), composed.puml, change,
        repo_root=repo_root, catalogs=catalogs, diagram_type=str(module.name),
    )
    svg, warnings = drawn.svg, drawn.warnings
    checks = module.structure_checks()
    before = findings(diagram_content(stored.get("diagram-entities"), stored.get("connections")), module.structure,
                      checks)
    now = findings(_content(applied.diagram_entities), module.structure, checks)
    judged = [_judged(one, commands, now, stored_path=stored_path, module=module, artifact_id=artifact_id)
              for one in candidates]
    return PartsPreview(applied.diagram_entities, svg, [*applied.notices, *warnings], _finding_rows(now, before), None,
                        list(applied.loose_ends), judged, drawn.laid_out, drawn.breaches, drawn.lines)
