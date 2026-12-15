"""Emit authored groupings — user-declared boxes the model does not hold.

Authored groupings are CONTENT, not layout: their labels carry information
(a "Write Requests" box says something no element type does), so they render
exactly as declared — before any computed grouping, members in declared order.
Modelled containment wins for a member that is already visually nested.

Three things a group's declaration does not have to say:

* **How it looks.** Members that all sit in one domain give the group that domain's look; members
  drawn from several give the ArchiMate grouping look, which is what a grouping means when it is not
  a layer. The domain and its stereotype are supplied by the caller that owns that vocabulary — this
  module names no domain. An explicit ``stereotype`` still wins, for the group whose look is a
  deliberate exception.
* **Which drawing of an entity it means.** A member may name an occurrence id, so an entity drawn
  twice sits in a different group each time; ``claimed`` is keyed by alias, so one membership per
  *drawing* falls out rather than one per entity.
* **That it is flat.** A group may hold subgroups under ``groups``, nested to any depth, and a
  subgroup's members count towards its ancestors' domain — a box is one thing however deep it goes.
* **Who is in it, one by one.** A group may state a ``rule`` instead of a list — a domain, or an
  element type within its parent — and then holds what the rule admits. Who settles where is
  `src.domain.diagrams.grouping_membership`'s to say; a ruled group's members are laid out by the
  same component canvas a computed domain box uses.

The diagram's **own boxes** — those written down from computed ones — are drawn as the computed box was, so
that writing a box down moves nothing:

* a top-level box ruled by domain is stacked below the one before it by the hidden edge a computed layer box
  is (`_domain_boxes.stacked_below`);
* an own type box standing in a canvas — in a box ruled by domain, or directly in a layer — is offered to
  that canvas, which draws it where it places the type when the box holds exactly what the canvas lays out
  together (`_type_boxing`). Only one it cannot draw so is drawn here, after the canvas, with its members
  taken out of it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from src.domain.diagrams.authored_groupings import own_box_kind
from src.domain.diagrams.layout.box_aliases import authored_grouping_alias
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.rendering._authored_grouping_members import (
    ResolvedGroup,
    claimed_aliases,
    resolve_authored_members,
    without_drawn_inside,
)
from src.infrastructure.rendering._diagram_layout import wrapped_grid_lines
from src.infrastructure.rendering._domain_boxes import stacked_below
from src.infrastructure.rendering._type_boxing import CanvasLaidOut, OwnTypeBox

#: The look of a group whose members come from more than one domain: the ArchiMate grouping
#: notation (dashed border, no fill), which is what the notation means when a box is not a layer.
MIXED_DOMAIN_STEREOTYPE = "Grouping"


def group_stereotype(
    group: ResolvedGroup,
    *,
    domain_of: Callable[[EntityRecord], str],
    stereotype_of: Callable[[str], str],
) -> str:
    """The look this group should have, derived from what is in it.

    Derived rather than declared because the answer is already in the membership: a box holding one
    domain's elements *is* that domain, and one holding several is a grouping in the ArchiMate sense.
    An explicit ``stereotype`` is honoured ahead of the derivation, so a deliberate exception stays
    expressible — nothing in the repository needs one, which is the point.
    """
    declared = str(group.declaration.get("stereotype") or "").strip()
    if declared:
        return declared
    domains = {domain_of(record) for record in group.all_records()}
    if len(domains) == 1:
        return stereotype_of(next(iter(domains)))
    return MIXED_DOMAIN_STEREOTYPE


@dataclass
class GroupingsDrawn:
    """The diagram's groupings as a body draws them: the lines of those drawn at the top, and the own type
    boxes standing directly in a layer, which that layer's canvas is offered before they are drawn here."""

    lines: list[str] = field(default_factory=list)
    _in_layers: dict[str, list[ResolvedGroup]] = field(default_factory=dict)
    _emitter: _GroupEmitter | None = None

    def own_type_boxes(self, layer: str) -> list[OwnTypeBox]:
        """The own type boxes standing directly in *layer*, as its canvas may draw them."""
        emitter = self._emitter
        return [emitter.own_type_box(group) for group in self._in_layers.get(layer, ())] if emitter else []

    def left_by_canvas(self, layer: str, laid_out: CanvasLaidOut, *, indent: str) -> list[str]:
        """The lines of *layer*'s own type boxes its canvas did not draw in place."""
        emitter = self._emitter
        if emitter is None:
            return []
        return emitter.emit(emitter.not_among(self._in_layers.get(layer, []), laid_out.drawn), indent=indent)


def render_authored_groupings(
    authored_groupings: list[dict[str, object]],
    *,
    render_entities: list[EntityRecord],
    domain_entities: dict[str, list[EntityRecord]],
    render_entity: Callable[..., list[str]],
    domain_of: Callable[[EntityRecord], str],
    stereotype_of: Callable[[str], str],
    direction_hints: dict[tuple[str, str], str] | None = None,
    ruled_canvas: RuledCanvas | None = None,
    connection_alias_pairs: frozenset[frozenset[str]] = frozenset(),
    drawn_inside: frozenset[str] = frozenset(),
) -> GroupingsDrawn:
    """Every authored grouping, drawn; claimed members leave the domain pools.

    A ruled grouping chooses from what *domain_entities* still holds — the top-level elements no
    element nests — and lays its members out through *ruled_canvas*.

    ``direction_hints`` (when given) receives left/right hints for connections whose
    BOTH endpoints sit in the same group, following the declared member order — so
    intra-group arrows run along the group instead of stacking members vertically.
    Groups an author drew are never chained to each other: a hidden edge from one box to another, by
    their own aliases or by their members', crashes GraphViz shape-dependently, and the
    crash is drawn as the picture. Groups an arrow joins rank by its direction hint;
    groups none joins are left where GraphViz puts them. The diagram's own layer boxes are stacked as the
    computed ones are, by the one edge between each and the next that no relation already ranks.

    A top-level grouping that is one of the diagram's own *type* boxes stands in its members' layer: it is
    kept for that layer's canvas (`GroupingsDrawn`), and the rest are drawn here.

    A member in *drawn_inside* is nested in an element drawn in the same box (`release_authored_members`):
    that element draws it, so the box does not draw it a second time."""
    resolved_groups = without_drawn_inside(resolve_authored_members(
        authored_groupings,
        render_entities,
        free=[entity for entities in domain_entities.values() for entity in entities],
        domain_of=domain_of,
    ), drawn_inside)
    emitter = _GroupEmitter(
        render_entity=render_entity,
        domain_of=domain_of,
        stereotype_of=stereotype_of,
        direction_hints=direction_hints,
        ruled_canvas=ruled_canvas,
        connection_alias_pairs=connection_alias_pairs,
    )
    emitter.order_members = _member_count(resolved_groups) <= _HIDDEN_CHAIN_MEMBER_BUDGET
    in_a_layer = [group for group in resolved_groups if _stands_in_a_canvas(group)]
    by_layer: dict[str, list[ResolvedGroup]] = {}
    for group in in_a_layer:
        by_layer.setdefault(domain_of(next(group.all_records())), []).append(group)
    drawn = GroupingsDrawn(
        emitter.emit(
            [group for group in resolved_groups if all(group is not one for one in in_a_layer)], indent="",
            stacks_layers=True,
        ),
        by_layer, emitter,
    )
    taken_aliases = claimed_aliases(resolved_groups)
    for domain in list(domain_entities):
        domain_entities[domain] = [
            entity
            for entity in domain_entities[domain]
            if normalize_puml_alias(entity.display_alias) not in taken_aliases
        ]
    return drawn


def _stands_in_a_canvas(group: ResolvedGroup) -> bool:
    """Whether *group* is an own type box a canvas could draw: of that kind, holding something, and flat."""
    return own_box_kind(group.declaration) == "type" and bool(group.members) and not group.subgroups


#: Above this many boxed members, the hidden ordering chains are dropped.
#:
#: They are a *cosmetic* hint — they line members up inside their box — and at scale they stop being
#: free: a 35-node view across 7 boxes made GraphViz throw `IllegalStateException` from
#: `DotStringFactory.solve`, and PlantUML answered by writing a page of stack trace where the picture
#: should be. Bisected against the repo's own `plantuml.jar`: removing only the `-[hidden]` lines
#: renders the same view in ~2 s. The clusters are fine and `linetype ortho` is not the trigger.
#:
#: A threshold rather than removing them outright because below it they are what makes a small boxed
#: view read in a sensible order, and small boxed views are the common case.
_HIDDEN_CHAIN_MEMBER_BUDGET = 24


def _member_count(groups: list[ResolvedGroup]) -> int:
    return sum(len(group.members) + _member_count(group.subgroups) for group in groups)


#: Lays out a ruled grouping's own members inside its box: the members, the box's stereotype, the
#: indent of what goes inside, a namespace keeping this canvas's aliases apart from another's, and the own
#: type boxes standing in the box, of which it draws those that hold what it lays out together.
RuledCanvas = Callable[[list[EntityRecord], str, str, str, Sequence[OwnTypeBox]], CanvasLaidOut]


@dataclass
class _GroupEmitter:
    """Emits a group tree, allocating one alias per box and ranking siblings at each level."""

    render_entity: Callable[..., list[str]]
    domain_of: Callable[[EntityRecord], str]
    stereotype_of: Callable[[str], str]
    direction_hints: dict[tuple[str, str], str] | None
    ruled_canvas: RuledCanvas | None = None
    connection_alias_pairs: frozenset[frozenset[str]] = frozenset()
    #: Set once from the whole tree, so a nested `emit` cannot re-decide it per level.
    order_members: bool = True
    _counter: int = 0
    _rank_by_alias: dict[str, int] = field(default_factory=dict)
    #: The rank kept for an own type box offered to a canvas, by the group's identity: its alias is the same
    #: whether the canvas draws it or this emitter does.
    _rank_kept: dict[int, int] = field(default_factory=dict)

    def _rank_of(self, group: ResolvedGroup) -> int:
        if id(group) not in self._rank_kept:
            self._counter += 1
            self._rank_kept[id(group)] = self._counter
        return self._rank_kept[id(group)]

    def own_type_box(self, group: ResolvedGroup) -> OwnTypeBox:
        """*group* as a canvas draws it: under its label, its look and the alias this emitter gives it."""
        return OwnTypeBox(
            label=group.label, alias=authored_grouping_alias(self._rank_of(group)),
            stereotype=group_stereotype(group, domain_of=self.domain_of, stereotype_of=self.stereotype_of),
            records=tuple(record for record, _alias in group.members),
        )

    def not_among(self, groups: list[ResolvedGroup], boxes: Sequence[OwnTypeBox]) -> list[ResolvedGroup]:
        """*groups* without those drawn as one of *boxes*."""
        drawn = {box.alias for box in boxes}
        return [
            group for group in groups
            if id(group) not in self._rank_kept or authored_grouping_alias(self._rank_kept[id(group)]) not in drawn
        ]

    def emit(self, groups: list[ResolvedGroup], *, indent: str, stacks_layers: bool = False) -> list[str]:
        """The lines of *groups*; with *stacks_layers*, own layer boxes among them are stacked in their order."""
        lines: list[str] = []
        layer_above: tuple[str, set[str]] | None = None
        for group in groups:
            if group.is_empty():
                continue
            rank = self._rank_of(group)
            group_alias = authored_grouping_alias(rank)
            stereotype = group_stereotype(group, domain_of=self.domain_of, stereotype_of=self.stereotype_of)
            lines.append(f'{indent}rectangle "{group.label}" <<{stereotype}>> as {group_alias} {{')
            member_aliases = group.own_aliases()
            subgroups = group.subgroups
            canvas = self.ruled_canvas if group.is_ruled else None
            if canvas is not None:
                # The canvas orders and chains what it lays out, as it does inside a domain box, and draws
                # the own type boxes standing in this one where it places their types.
                own = [record for record, _alias in group.members]
                offered = [self.own_type_box(subgroup) for subgroup in subgroups if _stands_in_a_canvas(subgroup)]
                laid_out = canvas(own, stereotype, indent + "  ", f"{group_alias}_", offered)
                lines.extend(laid_out.lines)
                member_aliases = [*member_aliases, *(alias for box in laid_out.drawn for alias in sorted(box.members))]
                subgroups = self.not_among(subgroups, laid_out.drawn)
            else:
                for record, _alias in group.members:
                    lines.extend(self.render_entity(record, indent + "  ", "right"))
            lines.extend(self.emit(subgroups, indent=indent + "  "))
            lines.append(f"{indent}}}")

            if canvas is None:
                lines.extend(self._chain(member_aliases, indent=indent))
                self._hint_within(member_aliases)
            elif stacks_layers and own_box_kind(group.declaration) == "domain":
                held = set(group.all_aliases())
                lines.extend(stacked_below(layer_above, group_alias, held, self.connection_alias_pairs))
                layer_above = (group_alias, held)
            for alias in member_aliases:
                self._rank_by_alias[alias] = rank
            lines.append("")
        self._hint_across()
        return lines

    def _chain(self, member_aliases: list[str], *, indent: str) -> list[str]:
        if not self.order_members:
            return []
        if len(member_aliases) > 4:
            return wrapped_grid_lines(member_aliases, main_axis="right", cross_axis="down", indent=indent)
        return [
            f"{indent}{member_aliases[idx]} -[hidden]right- {member_aliases[idx + 1]}"
            for idx in range(len(member_aliases) - 1)
        ]

    def _hint_within(self, member_aliases: list[str]) -> None:
        if self.direction_hints is None:
            return
        order = {alias: idx for idx, alias in enumerate(member_aliases)}
        for src in member_aliases:
            for tgt in member_aliases:
                if src != tgt:
                    self.direction_hints.setdefault((src, tgt), "right" if order[tgt] > order[src] else "left")

    def _hint_across(self) -> None:
        # An arrow between two different authored groups follows the DECLARED group
        # order — the authored top-down organization is intentional and outranks the
        # arrow's natural rank direction.
        if self.direction_hints is None:
            return
        for src, src_rank in self._rank_by_alias.items():
            for tgt, tgt_rank in self._rank_by_alias.items():
                if src_rank != tgt_rank:
                    self.direction_hints.setdefault((src, tgt), "down" if tgt_rank > src_rank else "up")
