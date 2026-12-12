"""Patch part of a diagram's layout: the entries an editor or an agent changed, applied to the one stored.

The write is the diagram edit's own (`edit_diagram(layout=…)`), so a patched layout is refused, pruned
and verified exactly as a whole block is. What is decided here is only what the patch applies *to*:

* the stored layout, where the diagram has one;
* otherwise the first layout — PlantUML's picture written down with its narrow gaps widened, once.
  A diagram is taken over from exactly the picture it had, so a patch that moves one element of an
  automatically laid-out diagram leaves every other element where it was drawn.

A patch whose entries moved under it (`LayoutConflict`) applies nothing. One naming what the diagram
does not hold is refused; where its caller states the revision it read (`base_revision`) and the diagram
is no longer at it, that refusal is the stale one a replacement gets (`DiagramChanged`), because the
diagram changing is then why the patch names it. A patch that applies is written whatever changed
elsewhere: each entry carries what it was read as. Intents are compiled and written by
`diagram_arrangement`, over the same base.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.diagram_layout_statement import DeclaresElementKinds, projected_geometry_of
from src.application.modeling.diagram_revision import refuse_a_stale_write
from src.application.verification._issue_serialization import diagnostic_text
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.laid_out_diagram import ProjectedGeometry
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, Layout, layout_as_written, read_layout
from src.domain.diagrams.layout.layout_checks import DiagramIdentities, NamesWhatIsNotHeld, pruned_to
from src.domain.diagrams.layout.layout_patch import LayoutPatch, patched, read_layout_patch
from src.infrastructure.rendering.layout.box_switching import BoxSwitching
from src.infrastructure.rendering.layout.diagram_picture import first_layout_of
from src.infrastructure.write.artifact_write.named_diagram import diagram_a_write_names

from .diagram_edit import edit_diagram
from .parse_existing import ParsedDiagram, parse_diagram_file
from .types import WriteResult

#: The layout a diagram starts from when it has none: from its body and frontmatter.



@dataclass(frozen=True)
class LayoutPatchResult:
    """The diagram write, the layout block the diagram holds after it (empty: none), and the patch applied;
    and, where the write changed them, the groupings the diagram holds after it."""

    write: WriteResult
    layout: dict[str, object]
    patch: Mapping[str, object]
    groupings: list[dict[str, object]] | None = None
    #: What the write's box switches did, where it turned any: an automatic box removed by its rule key.
    boxes: BoxSwitching | None = None

    def as_answer(self, *, with_patch: bool, roots: Sequence[Path]) -> dict[str, object]:
        """What REST and MCP answer for it; the patch only for a caller that did not state it. What the
        write said is told as every write answer tells it: a place inside *roots* relative to them."""
        write = self.write
        return {
            "artifact_id": write.artifact_id, "wrote": write.wrote,
            "warnings": [diagnostic_text(warning, roots) for warning in write.warnings],
            "errors": [diagnostic_text(message, roots) for message in write.error_messages], "layout": self.layout,
            **({"patch": dict(self.patch)} if with_patch else {}),
            **({"authored_groupings": self.groupings} if self.groupings is not None else {}),
            **(self.boxes.answer() if self.boxes is not None else {}),
        }


def reconciled_layout(
    *, stored: object, patch: Mapping[str, object], identities: DiagramIdentities,
    warnings: list[str], place_members: Callable[[Layout], Layout] | None = None, taken_over: Layout | None = None,
) -> dict[str, object]:
    """The layout a diagram write stores when what the diagram holds changes in the same write (D12).

    The stored layout with the editor's patch applied — each entry checked against what the editor read —
    less every entry naming what the diagram no longer holds: placed instances keep their places, removed
    ones and their routes go, each named in *warnings*. Unstated boxes are fitted round their members when the
    picture is composed.
    Raises `LayoutConflict` or `MalformedLayout` (a ValueError) for a patch that cannot apply. *taken_over*,
    where given, is what the patch applies to instead — the picture written down whole — while each entry is
    still checked against what was read, *stored*.
    """
    read = read_layout(stored) if isinstance(stored, Mapping) and stored else Layout()
    base = taken_over if taken_over is not None else read
    return layout_as_written(matched_to(patched(base, read_layout_patch(patch), stored=read), identities,
                                        place_members, warnings))


def matched_to(
    layout: Layout, identities: DiagramIdentities, place_members: Callable[[Layout], Layout] | None,
    warnings: list[str],
) -> Layout:
    """*layout* less every entry naming what the diagram no longer holds, then — where it still states
    something — handed to *place_members* to place what appeared and fit the boxes it does not state.

    What went is named in *warnings*, in the sentence every write uses for it (`said_as_dropped`): the
    write that follows is handed a layout already cut down, so it has nothing left to report."""
    kept, dropped = pruned_to(layout, identities)
    if (said := dropped.said_as_dropped()) is not None:
        warnings.append(said)
    if place_members is not None and not kept.states_nothing():
        kept = place_members(kept)
    return kept


def stored_diagram(repo_root: Path, verifier: ArtifactVerifier, artifact_id: str) -> ParsedDiagram:
    """The diagram *artifact_id* as its file holds it, to be arranged. Raises ValueError where there is none,
    and where its type is not arranged on the canvas (`arranges_on_canvas`), naming the types that are."""
    find = verifier.registry.find_file_by_id if verifier.registry is not None else None
    diagram_path = diagram_a_write_names(repo_root, artifact_id, find)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found")
    parsed = parse_diagram_file(diagram_path)
    catalog = verifier.runtime_catalogs.diagram_types
    stated = diagram_type_of(parsed.frontmatter)
    kind = catalog.find_diagram_type(stated)
    if kind is None or not kind.arranges_on_canvas:
        arranging = sorted(key for key, module in catalog.all_diagram_types().items() if module.arranges_on_canvas)
        raise ValueError(
            f"Diagram '{artifact_id}' is a {stated} diagram, which is not arranged on the canvas; "
            f"the types that are: {', '.join(arranging)}."
        )
    return parsed


def arranged_by(
    parsed: ParsedDiagram, repo_root: Path, ontology: DeclaresElementKinds, *, taking_over: bool = True,
) -> tuple[Layout, Layout]:
    """The layout *parsed* stores (empty where none), and the one a change to it applies to: the stored
    one, or — where it stores none and the change states geometry (*taking_over*) — its first layout
    (`first_layout_of`: PlantUML's picture, as drawn). Asked here, for every writer of a layout, rather than
    handed in by each transport.

    Refuses, as `MalformedLayout`, a stored block that cannot be read: a write must not build on it.
    """
    raw = parsed.frontmatter.get(LAYOUT_KEY)
    stored = read_layout(raw) if isinstance(raw, Mapping) and raw else Layout()
    if stored.states_nothing() and taking_over:
        return stored, first_layout_of(parsed.puml_body, parsed.frontmatter, repo_root, ontology)
    return stored, stored


def patch_diagram_layout(
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    assert_write_root: Callable[[Path], None],
    artifact_id: str,
    patch: Mapping[str, object],
    ontology: DeclaresElementKinds,
    dry_run: bool,
    base_revision: str | None = None,
) -> LayoutPatchResult:
    """Apply *patch* to *artifact_id*'s layout and write it.

    Raises ValueError for a refused patch: `NamesWhatIsNotHeld` for one naming what the diagram does not
    hold, or — where the diagram is no longer at *base_revision*, the revision its caller read —
    `DiagramChanged` in its place.
    """
    parsed = stored_diagram(repo_root, verifier, artifact_id)
    change = read_layout_patch(patch)
    try:
        projection = projected_geometry_of(parsed.frontmatter, ontology, repo_root)
        if projection is not None:
            _refuse_undrawn_entries(change, projection)
        stored, base = arranged_by(parsed, repo_root, ontology)
        block = layout_as_written(patched(base, change, stored=stored))
        write = edit_diagram(
            assert_write_root=assert_write_root, repo_root=repo_root, verifier=verifier,
            clear_repo_caches=clear_repo_caches, artifact_id=artifact_id, layout=block, dry_run=dry_run,
        )
    except NamesWhatIsNotHeld:
        if base_revision is not None:
            refuse_a_stale_write(artifact_id, read=base_revision, source=parsed.raw_text)
        raise
    return LayoutPatchResult(write=write, layout=block, patch=patch)


def _refuse_undrawn_entries(patch: LayoutPatch, projection: ProjectedGeometry) -> None:
    """Only entries that set geometry must name projected content. A reset can remove stale geometry."""
    allowed = {
        "elements": frozenset(projection.alias_by_instance), "boxes": frozenset(),
        "relations": frozenset(projection.relations), "z": frozenset(projection.alias_by_instance),
    }
    unknown = [
        f"{section} {key}" for section, entries in patch.sections.items() for key, entry in entries.items()
        if entry.value is not None and key not in allowed[section]
    ]
    if unknown:
        raise NamesWhatIsNotHeld(f"The layout names content outside the projected diagram: {', '.join(unknown)}.")
