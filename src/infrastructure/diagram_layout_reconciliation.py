"""The layout a diagram is drawn from once a change to what it holds and to where things sit applies.

One answer for the two places that need it — the save of a diagram replaced whole and the preview of a canvas
session's unsaved steps — so the picture a session shows is the one its Save stores (D12):

* the base is the stored layout, or none where the change returns the diagram to automatic layout;
* a change that places something on a diagram drawn automatically takes the picture over first: the new
  picture PlantUML draws is written down whole (`first_layout_of`), so moving one card leaves every other
  where it was drawn rather than free to move on the next redraw;
* the change's patch applies to that base, entries naming what the diagram no longer holds go, and what
  appeared is placed beside its neighbours on the picture (`placed_on_its_picture`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from src.application.modeling.diagram_identities import diagram_identities, drawn_instances, strings_of
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, Layout
from src.infrastructure.rendering.layout.diagram_picture import first_layout_of, placed_on_its_picture
from src.infrastructure.write.artifact_write.diagram_layout_patch import reconciled_layout


@dataclass(frozen=True)
class LayoutChange:
    """What a write or a session states about the layout beside what the diagram holds."""

    #: Entries of the layout patch, as `PATCH …/layout` takes them; empty states none.
    patch: Mapping[str, object]
    #: The stored layout set aside first: the diagram returned to automatic layout.
    automatic: bool = False


def _states_a_place(patch: Mapping[str, object]) -> bool:
    return any(patch.get(section) for section in ("elements", "boxes", "relations"))


def reconciled_source_and_layout(
    stored: Mapping[str, object], statements: Mapping[str, object], source: str, change: LayoutChange, *,
    repo_root: Path, ontology: DeclaresElementKinds, warnings: list[str],
) -> tuple[str, dict[str, object]]:
    """The source to store and the layout block the diagram *statements* describe is drawn from, after *change*.

    *stored* is the diagram's frontmatter as stored and *source* the body generated for *statements*. Raises
    `LayoutConflict` or `MalformedLayout` for a patch that cannot apply, and `NotDrawn` where a picture has to
    be read and cannot be. An entry of the stored layout that names what *statements* no longer hold is left
    out and named in *warnings*.
    """
    base = {} if change.automatic else stored.get(LAYOUT_KEY) or {}
    taken_over = first_layout_of(source, statements, repo_root, ontology) if not base and _states_a_place(
        change.patch) else None
    identities = diagram_identities(
        entity_ids_used=strings_of(statements.get("entity-ids-used")),
        connection_ids_used=strings_of(statements.get("connection-ids-used")),
        diagram_entities=statements.get("diagram-entities"), diagram_connections=statements.get("connections"),
        authored_groupings=statements.get("authored-groupings"), bindings=statements.get("bindings") or None,
    )
    previous = drawn_instances(
        strings_of(stored.get("entity-ids-used")), stored.get("diagram-entities"), stored.get("bindings"),
    )
    changed = previous != identities.instances or stored.get("authored-groupings") != statements.get(
        "authored-groupings")
    placed_source = source

    def place(layout: Layout) -> Layout:
        nonlocal placed_source
        placed_source, placed = placed_on_its_picture(
            placed_source, statements, layout, new=identities.instances - previous,
            repo_root=repo_root, ontology=ontology,
        )
        return placed

    layout = reconciled_layout(
        stored=base, patch=change.patch, identities=identities, place_members=place if changed else None,
        taken_over=taken_over, warnings=warnings,
    )
    return placed_source, layout
