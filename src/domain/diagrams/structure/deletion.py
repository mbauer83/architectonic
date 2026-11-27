"""What deleting a node takes with it, re-anchors, joins up or is held by — before it happens.

The answer the canvas shows in its deletion prompt and the part command applies, so the two cannot
differ: "removing lifeline *Queue* removes 3 messages and 1 note". Everything comes from the
declaration — a connection's `on_target_delete`, a kind's `on_delete`, a reference's
`on_target_delete`, the spans over the deleted kind — and nothing here names a type.

Owner decisions this states generically: a step in a plain chain is joined to its successor and any
other shape leaves loose ends (Q6); a container holding nodes is deleted only once they move (Q1);
what a deleted node types is cleared or retargeted by the author's choice, never silently (Q10); a
node whose arms hold nodes keeps one arm inline or takes them all, by the author's choice (Q7).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src.domain.diagrams.structure._deletion_arms import (
    ArmChoice,
    ArmsUnchosen,
    KeepArm,
    RemoveArms,
    prepared_arms,
    removal_closure,
)
from src.domain.diagrams.structure._deletion_arms import (
    bridged_degree as bridged_degree,
)
from src.domain.diagrams.structure._deletion_rewrites import (
    held_by,
    referenced_by_asking,
    rewrite_references,
)
from src.domain.diagrams.structure.content import DiagramContent, Link
from src.domain.diagrams.structure.declaration import Bridge, RefuseWhileConnected, StructureDeclaration
from src.domain.diagrams.structure.findings import STRUCTURE_CODES


@dataclass(frozen=True)
class MoveHeldTo:
    """Move what the deleted container holds into `container` first (Q1)."""

    container: str


@dataclass(frozen=True)
class ClearReferences:
    """Clear what names the deleted node (an attribute it types keeps no type, Q10)."""


@dataclass(frozen=True)
class RetargetReferences:
    """Point what names the deleted node at `to` instead (Q10)."""

    to: str


type Resolution = MoveHeldTo | ClearReferences | RetargetReferences | ArmChoice

ResolutionName = Literal["move-held", "clear-references", "retarget-references", "keep-arm", "remove-arms"]


@dataclass(frozen=True)
class Blocked:
    """The deletion waits for a choice, or cannot happen; `holding` names what holds it."""

    reason: str
    holding: tuple[str, ...]
    resolutions: tuple[ResolutionName, ...]
    code: str = STRUCTURE_CODES["deletion"].refusal


@dataclass(frozen=True)
class Consequences:
    """The content after the deletion, and what it did beyond removing the one node."""

    content: DiagramContent
    removed: tuple[str, ...]
    removed_links: tuple[str, ...]
    joined: tuple[str, ...]
    rewritten: tuple[str, ...]
    loose_ends: tuple[str, ...]


type DeletionOutcome = Consequences | Blocked


def consequences(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, resolution: Resolution | None = None,
) -> DeletionOutcome:
    node = content.node(node_id)
    if node is None:
        return Blocked(f"'{node_id}' is not on the diagram", (node_id,), ())
    if (held := _held_check(content, declaration, node_id, resolution)) is not None:
        return held
    if (asked := _reference_check(content, declaration, node_id, resolution)) is not None:
        return asked
    if refused := tuple(
        link.source for link in content.links_to(node_id)
        if isinstance(declaration.target_deletion(link.connection_type), RefuseWhileConnected)
    ):
        return Blocked(f"'{node_id}' is still connected from {', '.join(refused)}", refused, ())
    arms = prepared_arms(
        _moved_into(content, declaration, node_id, resolution), declaration, node_id,
        resolution if isinstance(resolution, KeepArm | RemoveArms) else None,
    )
    if isinstance(arms, ArmsUnchosen):
        return Blocked(
            f"'{node_id}' has arms holding steps: {', '.join(arms.arms)}; keep one inline or remove them all",
            arms.arms, ("keep-arm", "remove-arms"),
        )
    moved = arms.content
    removed = (*removal_closure(moved, declaration, node_id), *arms.removed)
    joins, loose = _joins(moved, declaration, node_id)
    rewritten, survivors = rewrite_references(moved, declaration, removed, resolution_target(resolution))
    kept = {node.id for node in survivors}
    gone = (*removed, *(node.id for node in moved.nodes if node.id not in kept and node.id not in removed))
    links = tuple(
        joins.get(link.id, link) for link in moved.links
        if link.id in joins or not ({link.source, link.target} & set(gone))
    )
    after = moved.with_nodes(survivors).with_links(links)
    return Consequences(
        content=after,
        removed=gone,
        removed_links=tuple(link.id for link in content.links if after.link(link.id) is None),
        joined=tuple(joins),
        rewritten=rewritten,
        loose_ends=loose,
    )


def resolution_target(resolution: Resolution | None) -> str | None | Literal["clear"]:
    match resolution:
        case RetargetReferences(to=to):
            return to
        case ClearReferences():
            return "clear"
        case _:
            return None


def _held_check(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, resolution: Resolution | None,
) -> Blocked | None:
    held = held_by(content, declaration, node_id)
    if not held or declaration.node_deletion(str(content.kind_of(node_id))) != "refuse-while-holding":
        return None
    match resolution:
        case MoveHeldTo(container=container) if (
            container != node_id and content.kind_of(container) == content.kind_of(node_id)
        ):
            return None
        case _:
            return Blocked(
                f"'{node_id}' holds {len(held)}: {', '.join(held)}; move them to another first", held, ("move-held",),
            )


def _reference_check(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, resolution: Resolution | None,
) -> Blocked | None:
    asking = referenced_by_asking(content, declaration, node_id)
    if not asking:
        return None
    match resolution:
        case ClearReferences():
            return None
        case RetargetReferences(to=to) if to != node_id and content.kind_of(to) == content.kind_of(node_id):
            return None
        case _:
            return Blocked(
                f"'{node_id}' is named by {', '.join(asking)}; clear those or point them elsewhere",
                asking, ("clear-references", "retarget-references"),
            )


def _moved_into(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, resolution: Resolution | None,
) -> DiagramContent:
    if not isinstance(resolution, MoveHeldTo):
        return content
    held = set(held_by(content, declaration, node_id))
    return content.with_links(tuple(
        Link(link.id, link.connection_type, link.source, resolution.container, link.fields)
        if link.target == node_id and link.source in held else link
        for link in content.links
    ))


def _joins(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str,
) -> tuple[dict[str, Link], tuple[str, ...]]:
    """The incoming link re-pointed at the successor, for a step in a plain chain; else the loose ends."""
    bridges = {
        name: deletion for name in declaration.connection_types
        if isinstance(deletion := declaration.target_deletion(name), Bridge)
    }
    incoming = tuple(link for link in content.links_to(node_id) if link.connection_type in bridges)
    outgoing = tuple(link for link in content.links_from(node_id) if link.connection_type in bridges)
    if not incoming or not outgoing:  # the first or last step: nothing on the other side to join
        return {}, ()
    plain = len(incoming) == 1 and len(outgoing) == 1
    if plain and outgoing[0].connection_type == bridges[incoming[0].connection_type].through:
        before = incoming[0]
        return {before.id: Link(before.id, before.connection_type, before.source, outgoing[0].target,
                                before.fields)}, ()
    return {}, tuple(dict.fromkeys((*(link.source for link in incoming), *(link.target for link in outgoing))))
