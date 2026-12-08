"""A stored diagram's layout, joined to the aliases a picture of the diagram draws things under.

The one place a frontmatter becomes a `LaidOutDiagram`: the layout it states, and for everything the
layout may name the alias the product draws it under. Every image path asks here, so the stored
picture, a lensed view and a download cannot disagree about which diagrams are drawn from a layout
or about what a key of one means.

A diagram is drawn from its layout only when it states one that can be read and may carry one. A
``manual-layout`` diagram keeps its hand-written body; a block that cannot be read is the verifier's
to report (E370) and the picture falls back to the arrangement the renderer chose, which is always
available. So is a layout that states nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from src.application.modeling.diagram_identities import (
    StatedAlias,
    StatedRelation,
    alias_by_instance,
    drawn_instances,
    drawn_relations_stated,
    occurrences_stated,
    relations_drawn_between,
    strings_of,
)
from src.application.modeling.diagram_render_input import render_entities_restored
from src.domain.artifact_id import MalformedArtifactIdError, canonical_entity_key, parse_entity_id
from src.domain.diagrams.authored_groupings import GROUPING_ID_KEY, check_groupings, states_a_ruled_grouping
from src.domain.diagrams.bindings import parse_bindings
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.grouping_membership import DrawingTraits, PlacedGrouping, place_in_groupings
from src.domain.diagrams.layout.laid_out_diagram import (
    DrawnKind,
    LaidOutDiagram,
    ProjectedGeometry,
    ProjectionDrawingInput,
    StatedGrouping,
)
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, Layout, MalformedLayout, read_layout
from src.domain.ontology_representation.ontology_types import EntityTypeInfo


class DeclaresElementKinds(Protocol):
    """What this asks of the ontology: which type an id's prefix names, which domain that type is of, and which
    records a diagram's type draws as shapes of its own."""

    def entity_type_prefixes(self) -> Mapping[str, str]: ...

    def all_entity_types(self) -> Mapping[str, EntityTypeInfo]: ...

    def own_shape_aliases(self, diagram_type: str, diagram_entities: object) -> Mapping[str, str]: ...

    def projected_geometry(
        self, diagram_type: str, drawing: Callable[[], ProjectionDrawingInput], repo_root: Path,
    ) -> ProjectedGeometry | None: ...


def _projection_input(frontmatter: Mapping[str, object]) -> ProjectionDrawingInput:
    rows = frontmatter.get("diagram-entities")
    bindings = frontmatter.get("bindings")
    derivations = frontmatter.get("view_derivations")
    connections = frontmatter.get("connections")
    return ProjectionDrawingInput(
        entities=render_entities_restored(
            dict(rows) if isinstance(rows, Mapping) else {},
            parse_bindings(bindings if isinstance(bindings, list) else None),
            [row for row in derivations if isinstance(row, dict)] if isinstance(derivations, list) else None,
        ),
        connections=[row for row in connections if isinstance(row, dict)] if isinstance(connections, list) else [],
    )


def projected_geometry_of(
    frontmatter: Mapping[str, object], ontology: DeclaresElementKinds, repo_root: Path,
) -> ProjectedGeometry | None:
    """The identities a projection draws, where the type supplies them."""
    return ontology.projected_geometry(diagram_type_of(frontmatter), lambda: _projection_input(frontmatter), repo_root)


def own_shapes_of(frontmatter: Mapping[str, object], ontology: DeclaresElementKinds) -> Mapping[str, str]:
    """The records *frontmatter*'s diagram draws as shapes of their own, by id, with their aliases."""
    return ontology.own_shape_aliases(diagram_type_of(frontmatter), frontmatter.get("diagram-entities"))


def stated_layout(frontmatter: Mapping[str, object]) -> Layout | None:
    """The layout *frontmatter* states and its diagram may be drawn from, or None for PlantUML's own."""
    if LAYOUT_KEY not in frontmatter or frontmatter.get("manual-layout") is True:
        return None
    try:
        layout = read_layout(frontmatter[LAYOUT_KEY])
    except MalformedLayout:
        return None
    return None if layout.states_nothing() else layout


def _kinds(
    frontmatter: Mapping[str, object], aliases: Mapping[str, str], ontology: DeclaresElementKinds
) -> dict[str, DrawnKind]:
    """What each drawn instance is, by alias: an occurrence is what its backing entity is."""
    backing = dict(occurrences_stated(frontmatter.get("diagram-entities"), frontmatter.get("bindings")))
    type_of_prefix, types = ontology.entity_type_prefixes(), ontology.all_entity_types()
    kinds: dict[str, DrawnKind] = {}
    for instance, alias in aliases.items():
        try:
            prefix = parse_entity_id(backing.get(instance, instance)).prefix
        except MalformedArtifactIdError:
            continue
        info = types.get(type_of_prefix.get(prefix, ""))
        if info is not None:
            kinds[alias] = DrawnKind(info.hierarchy[0] if info.hierarchy else "common", info.artifact_type)
    return kinds


def _stated(placed: PlacedGrouping[str], aliases: Mapping[str, str]) -> StatedGrouping:
    return StatedGrouping(
        grouping_id=str(placed.declaration.get(GROUPING_ID_KEY) or ""),
        members=tuple(aliases[member] for member in placed.members if member in aliases),
        groups=tuple(_stated(group, aliases) for group in placed.groups),
    )


def _groupings(
    frontmatter: Mapping[str, object], aliases: Mapping[str, str], kinds: Mapping[str, DrawnKind]
) -> tuple[StatedGrouping, ...]:
    """The groupings the diagram states with who settled in each; none where the statement is not sound."""
    stated = frontmatter.get("authored-groupings")
    if not stated or check_groupings(stated):
        return ()
    instances = drawn_instances(
        strings_of(frontmatter.get("entity-ids-used")), frontmatter.get("diagram-entities"), frontmatter.get("bindings")
    )

    def kind_of(instance: str) -> DrawnKind | None:
        return kinds.get(aliases.get(instance, ""))

    traits = DrawingTraits[str](
        domain_of=lambda instance: kind.domain if (kind := kind_of(instance)) else "",
        type_of=lambda instance: kind.element_type if (kind := kind_of(instance)) else "",
    )
    placement = place_in_groupings(
        stated,
        drawings=sorted(instances),
        named=lambda name: key if (key := canonical_entity_key(name)) in instances else None,
        traits=traits,
    )
    return tuple(_stated(placed, aliases) for placed in placement.groupings)


def relations_stated(frontmatter: Mapping[str, object]) -> dict[str, StatedRelation]:
    """Every relation *frontmatter*'s diagram draws, by key, with its ends and its type."""
    return drawn_relations_stated(
        strings_of(frontmatter.get("connection-ids-used")), frontmatter.get("diagram-entities"),
        frontmatter.get("connections"), frontmatter.get("bindings"),
    )


def laid_out_diagram(
    frontmatter: Mapping[str, object], ontology: DeclaresElementKinds, stated_alias: StatedAlias, *,
    repo_root: Path | None = None,
) -> LaidOutDiagram | None:
    """*frontmatter*'s layout with its joins to a picture made, or None where the diagram is drawn without one."""
    layout = stated_layout(frontmatter)
    return None if layout is None else joined_to_its_picture(
        frontmatter, layout, ontology, stated_alias, repo_root=repo_root,
    )


def joined_to_its_picture(
    frontmatter: Mapping[str, object], layout: Layout, ontology: DeclaresElementKinds, stated_alias: StatedAlias, *,
    repo_root: Path | None = None,
) -> LaidOutDiagram:
    """*layout* over the diagram *frontmatter* states, with the joins to a picture of it made: each element
    under the alias its record states (*stated_alias*), as the renderer declares it. A type whose content is
    projected (C4) answers what its projection draws, and its projection is its renderer: it reads the same
    stated alias from each element's record (`c4._resolve_model`), and adds the aliases of what it draws
    itself, so it is laid over the table rather than read beside it.

    Whatever the frontmatter itself says about a layout is not consulted: this is the join alone, for
    a layout that is not (or not yet) the stored one — the stored one goes through `laid_out_diagram`.
    """
    aliases = alias_by_instance(frontmatter, stated_alias, own_shapes_of(frontmatter, ontology))
    projection = (
        projected_geometry_of(frontmatter, ontology, repo_root)
        if repo_root is not None else None
    )
    relations = relations_stated(frontmatter)
    if projection is not None:
        instances = drawn_instances(
            strings_of(frontmatter.get("entity-ids-used")), frontmatter.get("diagram-entities"),
            frontmatter.get("bindings"),
        )
        aliases.update((key, alias) for key, alias in projection.alias_by_instance.items() if key in instances)
        return LaidOutDiagram(
            layout=layout,
            instance_by_alias={alias: instance for instance, alias in aliases.items()},
            relations={key: ends for key, ends in projection.relations.items() if key in relations},
            boxes_are_computed=False,
            projected=True,
        )
    kinds = _kinds(frontmatter, aliases, ontology)
    return LaidOutDiagram(
        layout=layout,
        instance_by_alias={alias: instance for instance, alias in aliases.items()},
        relations=relations_drawn_between(relations, aliases),
        groupings=_groupings(frontmatter, aliases, kinds),
        kinds=kinds,
        boxes_are_computed=not states_a_ruled_grouping(frontmatter.get("authored-groupings")),
    )
