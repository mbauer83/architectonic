"""A diagram replaced with a composition, and its model commands with it: one save for both transports.

What `PUT /api/diagrams/{id}`, MCP `artifact_replace_diagram` and the patch that saves a session as one
replacement all run: the composition rendered once (`diagram_composition`), the layout the replacement
stores — its whole block, or a patch reconciled with the new membership (D12) — and the write itself, with
any model commands in the same staged write. Below both transports, so the two cannot come to save a canvas
differently; apart from the composition, which a preview and a creation render without replacing anything.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, layout_as_written, read_layout
from src.domain.diagrams.rendering_options import stated_options
from src.infrastructure.diagram_composition import (
    DiagramNotStored,
    DiagramReplacement,
    RenderedComposition,
    render_composition,
)
from src.infrastructure.diagram_layout_reconciliation import LayoutChange, reconciled_source_and_layout
from src.infrastructure.purpose_lines_wire import entries_as_stated
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.diagram_recorded_entities import left_by_a_restated_member_list
from src.infrastructure.write.artifact_write.parse_existing import ParsedDiagram, parse_diagram_file
from src.infrastructure.write.artifact_write.types import WriteResult


def each_path(changed: Callable[[Path], None]) -> Callable[[Path | list[Path]], None]:
    """*changed* told of one file, or of every file a staged commit published: what `replace_diagram` reports to."""
    def told(paths: Path | list[Path]) -> None:
        for path in paths if isinstance(paths, list) else [paths]:
            changed(path)

    return told


def source_and_layout_to_store(
    artifact_id: str, body: DiagramReplacement, composed: RenderedComposition,
    repo_root: Path, ontology: DeclaresElementKinds, repo: Any, warnings: list[str],
) -> tuple[str, dict[str, object] | None]:
    """*body*'s whole layout, or its patch applied to the stored one and pruned to the new membership, with
    what the pruning took named in *warnings*."""
    if body.layout_patch is not None and body.layout is not None:
        raise ValueError("State either layout or layout_patch, not both.")
    if body.layout_patch is None and not body.layout_automatic and (body.layout is not None or not body.refit):
        return composed.puml, body.layout
    record = repo.get_diagram(artifact_id)
    if record is None or not Path(record.path).exists():
        raise DiagramNotStored(f"Diagram '{artifact_id}' not found")
    before = parse_diagram_file(Path(record.path)).frontmatter
    if before.get(LAYOUT_KEY) and composed.boxes.handed_over:  # a box handed over is placed where its rule was
        carried = read_layout(before[LAYOUT_KEY]).with_boxes_also_under(composed.boxes.handed_over)
        before = {**before, LAYOUT_KEY: layout_as_written(carried)}
    patch = body.layout_patch.stated() if body.layout_patch is not None else {}
    # A stored box whose members a grouping intent changed is fitted again, unless the patch places it.
    stored_boxes = read_layout(before[LAYOUT_KEY]).boxes if before.get(LAYOUT_KEY) else {}
    placed = (body.layout_patch.boxes if body.layout_patch is not None else None) or {}
    if refit := [key for key in body.refit if key in stored_boxes and key not in placed]:
        patch["boxes"] = {**patch["boxes"], **dict.fromkeys(refit)} if placed else dict.fromkeys(refit)
    return reconciled_source_and_layout(
        before, composed.statements(body), composed.puml, LayoutChange(patch, automatic=body.layout_automatic),
        repo_root=repo_root, ontology=ontology, warnings=warnings,
    )


#: How a replacement is written once its model commands are staged: over the staged repo, by its verifier.
type SaveInto = Callable[[Path, Any, Any, Callable[[Path], None], bool], WriteResult]


def replace_diagram(
    artifact_id: str, body: DiagramReplacement, *, root: Path, catalogs: RuntimeCatalogs, live_repo: Any,
    live_verifier: Any, clear_caches: Callable[[Path | list[Path]], None],
) -> WriteResult:
    """Replace *artifact_id* with *body*, and its model commands with it, in one write (or one dry run).

    Called inside the transport's authorized write. Raises `LayoutConflict` for a stale layout entry, and
    `ValueError` for anything else it refuses — `refuse_an_unsafe_replacement` says which are checked first.
    """
    from src.application.candidate_repository import committed_repository  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.canvas_commands import canvas_save  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_edit import edit_diagram  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.enterprise_edit_arguments import KEYWORDS_UNSET  # noqa: PLC0415

    def save(repo_root: Path, repo: Any, verifier: Any, clear: Callable[[Path], None], dry_run: bool) -> WriteResult:
        parsed, left = _stored(artifact_id, repo), []
        stored = parsed.frontmatter if parsed is not None else None
        # A member the composition leaves out takes what the diagram states of its drawings with it.
        stating = body if parsed is None else body.model_copy(update=dict(zip(
            ("diagram_entities", "authored_groupings"), left_by_a_restated_member_list(
                parsed, entity_ids=body.entity_ids, diagram_entities=body.diagram_entities,
                authored_groupings=body.authored_groupings, warnings=left), strict=True)))
        identified = stating.identified(catalog=verifier.runtime_catalogs.diagram_types, stored_frontmatter=stored)
        stored_options = stated_options(stored or {})
        composed = render_composition(
            identified, repo=repo, repo_root=repo_root, stored_options=stored_options, switches_from=stored_options,
        )
        composed = replace(composed, boxes=composed.boxes.identified(artifact_id))
        source, layout = source_and_layout_to_store(
            artifact_id, identified, composed, root, catalogs.ontology, live_repo, left,
        )
        written = edit_diagram(
            assert_write_root=assert_engagement_write_root, repo_root=repo_root, verifier=verifier,
            clear_repo_caches=clear, artifact_id=artifact_id, repo=live_repo, puml=source,
            name=body.name, group=body.group, keywords=KEYWORDS_UNSET, diagram_entities=composed.diagram_entities,
            diagram_connections=composed.diagram_connections, entity_ids_used=composed.entity_ids_used,
            connection_ids_used=composed.connection_ids_used, authored_groupings=composed.authored_groupings,
            layout=layout, version=body.version, status=body.status, tlp=body.tlp,
            bindings=composed.conn_bindings or None, dry_run=dry_run,
            **body.stated_viewpoint(),
            stakeholders=entries_as_stated(body.stakeholders), concerns=entries_as_stated(body.concerns),
            committed_repo=committed_repository(repo), manual_layout=body.manual_layout,
            rendering_options=body.rendering_options, boxes_handed_over=composed.boxes.handed_over,
        )
        return replace(written, warnings=[*written.warnings, *left]) if left else written

    from src.infrastructure.diagram_part_save import model_commands_of, with_parts_applied  # noqa: PLC0415
    from src.infrastructure.diagram_replacement_guard import refuse_an_unsafe_replacement  # noqa: PLC0415

    refuse_an_unsafe_replacement(artifact_id, body, repo=live_repo, repo_root=root, catalogs=catalogs)
    parts = with_parts_applied(
        artifact_id, body.diagram_type, body.commands, body.diagram_entities, repo=live_repo, catalogs=catalogs,
    )
    if isinstance(parts, WriteResult):
        return parts
    notices = parts.notices if parts is not None else ()
    if parts is not None:
        body = body.model_copy(update={"diagram_entities": parts.diagram_entities})
    if model_commands := model_commands_of(body.commands):
        result = canvas_save(model_commands, root, catalogs, body.dry_run, live_repo, save, clear_caches)
    else:
        result = save(root, live_repo, live_verifier, clear_caches, body.dry_run)
    return replace(result, warnings=[*notices, *result.warnings]) if notices else result


def _stored(artifact_id: str, repo: Any) -> ParsedDiagram | None:
    """The diagram *artifact_id* as *repo* stores it, opened where `find_file_by_id` locates it. A save with
    model commands reads through its stage, whose record names where the file stands there without bringing
    it in; the locator brings it in."""
    if repo.get_diagram(artifact_id) is None:
        return None
    path = repo.find_file_by_id(artifact_id)
    return parse_diagram_file(Path(path)) if path is not None and Path(path).exists() else None
