"""What deleting a node with arms does to them — a decision's branches, a fork's, a partition's body.

An **arm** is an outgoing bridging connection that is not the flow itself (`Bridge.through`): a
*then*, an *else*, a fork branch, a partition's first step. Its **nodes** are everything reached from
its first node along bridging connections, short of the node's continuation. Owner decision Q7: a
node whose arms hold nodes is deleted only once the author chooses to keep one arm inline (its first
node takes the deleted node's place, its last hands on to the continuation) or to remove every arm's
nodes with it. A node with one arm keeps it: removing a partition leaves its steps where they were.

Split from `deletion.py`, which decides what goes; this prepares the content so that what is left is
a plain chain the ordinary join (Q6) closes.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.diagrams.structure.content import DiagramContent, Link
from src.domain.diagrams.structure.declaration import Bridge, Cascade, StructureDeclaration


@dataclass(frozen=True)
class KeepArm:
    """Keep the arm the connection `link` starts, inline in the flow; the other arms go (Q7)."""

    link: str


@dataclass(frozen=True)
class RemoveArms:
    """Remove the nodes of every arm with the node (Q7)."""


type ArmChoice = KeepArm | RemoveArms


@dataclass(frozen=True)
class ArmsUnchosen:
    """The node has arms holding nodes and no choice was made."""

    arms: tuple[str, ...]


@dataclass(frozen=True)
class ArmsPrepared:
    """The content with the chosen arms removed or folded into the flow, and the nodes that went."""

    content: DiagramContent
    removed: tuple[str, ...]


def removal_closure(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> tuple[str, ...]:
    """The node and everything that goes with it by a cascading connection, transitively."""
    removed = [node_id]
    pending = [node_id]
    while pending:
        current = pending.pop()
        for link in content.links_to(current):
            cascades = isinstance(declaration.target_deletion(link.connection_type), Cascade)
            if cascades and content.node(link.source) is not None and link.source not in removed:
                removed.append(link.source)
                pending.append(link.source)
    return tuple(removed)


def _bridges(declaration: StructureDeclaration) -> dict[str, Bridge]:
    return {
        name: deletion for name in declaration.connection_types
        if isinstance(deletion := declaration.target_deletion(name), Bridge)
    }


def _flows(declaration: StructureDeclaration) -> frozenset[str]:
    return frozenset(bridge.through for bridge in _bridges(declaration).values())


def arms_of(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> tuple[Link, ...]:
    """The node's outgoing arm connections, in stored order."""
    bridging, flows = _bridges(declaration), _flows(declaration)
    return tuple(
        link for link in content.links_from(node_id)
        if link.connection_type in bridging and link.connection_type not in flows
    )


def _reach(content: DiagramContent, bridging: dict[str, Bridge], start: str, stop: frozenset[str]) -> set[str]:
    seen: set[str] = set()
    pending = [start]
    while pending:
        current = pending.pop()
        if current in seen or current in stop or content.node(current) is None:
            continue
        seen.add(current)
        pending.extend(link.target for link in content.links_from(current) if link.connection_type in bridging)
    return seen


def _continuations(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> tuple[Link, ...]:
    flows = _flows(declaration)
    return tuple(link for link in content.links_from(node_id) if link.connection_type in flows)


def _arm_nodes(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, arm: Link,
) -> tuple[str, ...]:
    bridging = _bridges(declaration)
    after = frozenset(
        found for link in _continuations(content, declaration, node_id)
        for found in _reach(content, bridging, link.target, frozenset({node_id}))
    )
    reached = _reach(content, bridging, arm.target, frozenset({node_id}) | after)
    return tuple(node.id for node in content.nodes if node.id in reached)


def _tail(content: DiagramContent, flows: frozenset[str], first: str, within: frozenset[str]) -> str:
    """The last node of the chain of flows from `first`, staying inside the arm."""
    current, seen = first, {first}
    while (step := next(
        (link.target for link in content.links_from(current)
         if link.connection_type in flows and link.target in within and link.target not in seen), None,
    )) is not None:
        current = step
        seen.add(current)
    return current


def prepared_arms(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, choice: ArmChoice | None,
) -> ArmsPrepared | ArmsUnchosen:
    """`content` with the node's arms dealt with as `choice` says, or the arms still to be chosen for."""
    arms = arms_of(content, declaration, node_id)
    if not arms:
        return ArmsPrepared(content, ())
    match choice:
        case KeepArm(link=link) if any(arm.id == link for arm in arms):
            kept = next(arm for arm in arms if arm.id == link)
        case RemoveArms():
            return _without(content, declaration, node_id, arms, None)
        case _ if len(arms) == 1:
            kept = arms[0]
        case _:
            return ArmsUnchosen(tuple(arm.id for arm in arms))
    return _without(content, declaration, node_id, tuple(arm for arm in arms if arm.id != kept.id), kept)


def _without(
    content: DiagramContent, declaration: StructureDeclaration, node_id: str, dropped: tuple[Link, ...],
    kept: Link | None,
) -> ArmsPrepared:
    gone = tuple(dict.fromkeys(
        removed
        for arm in dropped for arm_node in _arm_nodes(content, declaration, node_id, arm)
        for removed in removal_closure(content, declaration, arm_node)
    ))
    links = tuple(
        link for link in content.links
        if link.id not in {arm.id for arm in dropped} and not ({link.source, link.target} & set(gone))
    )
    survived = content.with_nodes(tuple(node for node in content.nodes if node.id not in gone)).with_links(links)
    return ArmsPrepared(_folded(survived, declaration, node_id, kept) if kept is not None else survived, gone)


def _folded(content: DiagramContent, declaration: StructureDeclaration, node_id: str, kept: Link) -> DiagramContent:
    """The kept arm made the node's flow, and its last node handed on to the node's continuation."""
    flows = _flows(declaration)
    through = _bridges(declaration)[kept.connection_type].through
    within = frozenset(_arm_nodes(content, declaration, node_id, kept))
    tail = _tail(content, flows, kept.target, within)
    continuations = {link.id for link in _continuations(content, declaration, node_id)}
    return content.with_links(tuple(
        Link(link.id, through, link.source, link.target) if link.id == kept.id
        else Link(link.id, link.connection_type, tail, link.target, link.fields) if link.id in continuations
        else link
        for link in content.links
    ))


def bridged_degree(content: DiagramContent, declaration: StructureDeclaration, node_id: str) -> int:
    """How many bridging connections reach or leave the node — what a loose end must gain to be reconnected."""
    bridging = _bridges(declaration)
    return sum(
        1 for link in content.links if link.connection_type in bridging and node_id in (link.source, link.target)
    )
