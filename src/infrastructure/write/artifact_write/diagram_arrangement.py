"""Arrange a diagram by intents: compiled in the domain (`arrange_intents`), written as one diagram edit.

The intents apply to the layout a hand-made patch would (`diagram_layout_patch`): the stored one, or —
where PlantUML still arranges the diagram and an intent states geometry — its first layout. Grouping
intents alone state no geometry, so a diagram PlantUML arranges stays so.

Layout intents alone write the layout. Grouping intents change what the diagram holds, so the write is
the one a canvas save makes when its membership changes (D12): the body regenerated for the new
groupings (`rendered_membership`), and in the same edit the layout pruned to what the diagram now holds,
with every box it does not state — a created grouping's, one whose members changed — fitted round its
members on the new picture.

A `delete_grouping` that names a box the renderer computes, by its rule key, makes the boxes of that kind the
diagram's own in the same edit (`automatic_box_removal`) and deletes the one it named.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

from src.application.modeling.diagram_identities import diagram_identities, strings_of
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.artifact_id import stable_id
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.arrange_intents import arranged, arranges, read_intents, regroups
from src.domain.diagrams.layout.layout_block import Layout, layout_as_written
from src.domain.diagrams.layout.layout_checks import DiagramIdentities
from src.domain.diagrams.layout.layout_intents import patch_between
from src.domain.diagrams.rendering_options import RENDERING_OPTIONS_KEY, stated_options
from src.infrastructure.rendering.layout.diagram_geometry import measure_intents
from src.infrastructure.rendering.layout.diagram_picture import NotDrawn, placed_on_its_picture

from .automatic_box_removal import MadeOwn, automatic_boxes_made_own
from .diagram_edit import edit_diagram
from .diagram_layout_patch import LayoutPatchResult, arranged_by, matched_to, stored_diagram
from .diagram_membership import RenderedMembership, rendered_membership


def arrange_diagram(
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    assert_write_root: Callable[[Path], None],
    store: object,
    artifact_id: str,
    stated: object,
    ontology: DeclaresElementKinds,
    dry_run: bool,
) -> LayoutPatchResult:
    """Apply the intents *stated* to *artifact_id* and write the result, for REST and MCP alike.

    Raises MalformedLayout for intents that are not well formed, NotDrawn where the diagram's picture
    cannot be drawn to measure them, and ValueError for one that cannot apply.
    """
    parsed = stored_diagram(repo_root, verifier, artifact_id)
    frontmatter = parsed.frontmatter
    intents = read_intents(stated)
    own = automatic_boxes_made_own(
        intents, parsed, repo_root=repo_root, store=store, verifier=verifier, artifact_id=artifact_id,
    )
    if own is not None:
        intents = own.intents
    kind = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type_of(frontmatter))
    if kind is not None and kind.structure.content_is_projected and regroups(intents):
        raise ValueError(
            f"Diagram '{artifact_id}' takes only arrangement changes because its projection determines "
            "its elements, relations and boundaries. Change the diagram's source to change what it draws."
        )
    try:
        drawn = measure_intents(intents, parsed, artifact_id, repo_root, ontology)
    except ValueError as refusal:
        raise NotDrawn(str(refusal)) from refusal
    stored, base = arranged_by(parsed, repo_root, ontology, taking_over=arranges(intents))
    # The boxes made own are placed where their rules placed them; the answer's patch says so, from *base*.
    carried = base.with_boxes_also_under(own.boxes.handed_over) if own is not None else base
    groupings = own.groupings if own is not None else frontmatter.get("authored-groupings")
    result = arranged(
        intents, groupings=groupings if isinstance(groupings, list) else [],
        diagram_id=stable_id(str(frontmatter.get("artifact-id", artifact_id))), layout=carried, drawn=drawn,
    )
    layout, membership, source = result.layout, None, None
    left: list[str] = []
    if result.groupings is not None:
        membership = _regenerated(repo_root, store, verifier, artifact_id, frontmatter, result.groupings, own)
        source = membership.puml
        statements = {
            **frontmatter, **_options_stated(frontmatter, own), "entity-ids-used": membership.entity_ids_used,
            "connection-ids-used": membership.connection_ids_used,
            "authored-groupings": membership.authored_groupings,
        }

        def place(stated: Layout) -> Layout:
            nonlocal source
            source, placed = placed_on_its_picture(
                membership.puml, statements, stated, new=frozenset(), repo_root=repo_root, ontology=ontology,
            )
            return placed

        layout = matched_to(layout, _identities(frontmatter, membership), place, left)
    block = layout_as_written(layout)
    write = edit_diagram(
        assert_write_root=assert_write_root, repo_root=repo_root, verifier=verifier,
        clear_repo_caches=clear_repo_caches, artifact_id=artifact_id, puml=source,
        entity_ids_used=membership.entity_ids_used if membership else None,
        connection_ids_used=membership.connection_ids_used if membership else None,
        authored_groupings=membership.authored_groupings if membership else None, layout=block, dry_run=dry_run,
        rendering_options=own.options if own is not None else None,
    )
    return LayoutPatchResult(
        replace(write, warnings=[*write.warnings, *left]) if left else write, block,
        patch_between(base, layout, stored=stored),
        membership.authored_groupings if membership else None, own.boxes if own is not None else None,
    )


def _regenerated(
    repo_root: Path, store: object, verifier: ArtifactVerifier, artifact_id: str,
    frontmatter: Mapping[str, object], groupings: list[dict[str, object]], own: MadeOwn | None,
) -> RenderedMembership:
    """The body for *groupings*, over the diagram's own membership stated — so it draws what it drew.

    Where the intents made automatic boxes the diagram's own, *groupings* already state them: the switches are
    drawn as turned, and turned from themselves, so nothing is written down a second time.
    """
    options = _options_stated(frontmatter, own).get(RENDERING_OPTIONS_KEY) if own is not None else None
    return rendered_membership(
        rendering_options=own.options if own is not None else None, switches_from=options,
        repo_root=repo_root, store=store, verifier=verifier, artifact_id=artifact_id,
        entity_ids=strings_of(frontmatter.get("entity-ids-used")),
        connection_ids=strings_of(frontmatter.get("connection-ids-used")), authored_groupings=groupings,
    )


def _options_stated(frontmatter: Mapping[str, object], own: MadeOwn | None) -> dict[str, dict[str, str]]:
    """The rendering options the diagram states once *own*'s switches are turned; nothing where none is."""
    if own is None:
        return {}
    return {RENDERING_OPTIONS_KEY: {**stated_options(frontmatter), **own.options}}


def _identities(frontmatter: Mapping[str, object], membership: RenderedMembership) -> DiagramIdentities:
    return diagram_identities(
        entity_ids_used=membership.entity_ids_used, connection_ids_used=membership.connection_ids_used,
        diagram_entities=frontmatter.get("diagram-entities"), diagram_connections=frontmatter.get("connections"),
        authored_groupings=membership.authored_groupings, bindings=frontmatter.get("bindings"),
    )
