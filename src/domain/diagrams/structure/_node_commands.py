"""The structural change each node and connection command makes — before any rule is asked.

Returns the changed content, or the one-line reason the command cannot even be stated (it names a
node that is not there, reuses an id). Whether the change is *allowed* is the rules' question, asked
by `part_commands` of the result.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from types import MappingProxyType

from src.domain.diagrams.structure.commands import (
    After,
    AtIndex,
    ConnectParts,
    CreatePart,
    DisconnectParts,
    EditPart,
    EndLink,
    MovePart,
    Slot,
)
from src.domain.diagrams.structure.content import DiagramContent, Link, Node
from src.domain.diagrams.structure.facets import EndDirection
from src.domain.diagrams.structure.findings import StructureRule

#: Why a command could not be stated, and under which rule that is reported.
type Unstated = tuple[StructureRule, str, tuple[str, ...]]


def create(content: DiagramContent, command: CreatePart, kinds: frozenset[str]) -> DiagramContent | Unstated:
    if command.kind not in kinds:
        return ("kind-cardinality", f"this diagram type has no '{command.kind}'", (command.node_id,))
    taken = content.ids() & {command.node_id, *(end.link_id for end in command.ends)}
    if taken:
        return ("unique", f"the id {', '.join(sorted(taken))} is already used", tuple(sorted(taken)))
    if missing := _missing(content, tuple(end.far for end in command.ends)):
        return missing
    node = Node(command.node_id, command.kind, MappingProxyType(dict(command.fields)))
    nodes = _inserted(content, node, command.at)
    links = (*content.links, *(_link_for(command.node_id, end) for end in command.ends))
    return content.with_nodes(nodes).with_links(links)


def edit(content: DiagramContent, command: EditPart) -> DiagramContent | Unstated:
    """Set fields on a node — or on a connection, whose ends' multiplicities, roles and label are its own fields."""
    node = content.node(command.node_id)
    link = content.link(command.node_id) if node is None else None
    if link is not None:
        changed = replace(link, fields=MappingProxyType(merged_fields(link.fields, command.fields)))
        return content.with_links(tuple(changed if other.id == link.id else other for other in content.links))
    if node is None:
        return ("reference", f"'{command.node_id}' is not on the diagram", (command.node_id,))
    changed = node.with_fields(merged_fields(node.fields, command.fields))
    return content.with_nodes(tuple(changed if other.id == node.id else other for other in content.nodes))


def move(content: DiagramContent, command: MovePart) -> DiagramContent | Unstated:
    node = content.node(command.node_id)
    if node is None:
        return ("reference", f"'{command.node_id}' is not on the diagram", (command.node_id,))
    if missing := _missing(content, tuple(end.far for end in command.ends)):
        return missing
    reordered = content if command.at is None else content.with_nodes(
        _inserted(content.with_nodes(tuple(other for other in content.nodes if other.id != node.id)), node, command.at)
    )
    replaced = {(end.connection, end.direction) for end in command.ends}
    kept = tuple(link for link in reordered.links if not _is_replaced(link, node.id, replaced))
    taken = {link.id for link in kept} & {end.link_id for end in command.ends}
    if taken:
        return ("unique", f"the id {', '.join(sorted(taken))} is already used", tuple(sorted(taken)))
    return reordered.with_links((*kept, *(_link_for(node.id, end) for end in command.ends)))


def connect(content: DiagramContent, command: ConnectParts, connections: frozenset[str]) -> DiagramContent | Unstated:
    if command.connection not in connections:
        return ("permitted-end", f"this diagram type has no '{command.connection}'", (command.link_id,))
    if command.link_id in content.ids():
        return ("unique", f"the id {command.link_id} is already used", (command.link_id,))
    if missing := _missing(content, (command.source, command.target)):
        return missing
    link = Link(command.link_id, command.connection, command.source, command.target,
                MappingProxyType(dict(command.fields)))
    return content.with_links((*content.links, link))


def disconnect(content: DiagramContent, command: DisconnectParts) -> DiagramContent | Unstated:
    if content.link(command.link_id) is None:
        return ("reference", f"'{command.link_id}' is not on the diagram", (command.link_id,))
    return content.with_links(tuple(link for link in content.links if link.id != command.link_id))


def merged_fields(fields: Mapping[str, object], changes: Mapping[str, object | None]) -> dict[str, object]:
    """`fields` with `changes` set; a change to None removes the field."""
    return {
        **{name: value for name, value in fields.items() if name not in changes},
        **{name: value for name, value in changes.items() if value is not None},
    }


def _missing(content: DiagramContent, ids: tuple[str, ...]) -> Unstated | None:
    absent = tuple(node_id for node_id in ids if content.node(node_id) is None)
    return ("reference", f"{', '.join(absent)} is not on the diagram", absent) if absent else None


def _link_for(node_id: str, end: EndLink) -> Link:
    match end.direction:
        case "out":
            return Link(end.link_id, end.connection, node_id, end.far)
        case "in":
            return Link(end.link_id, end.connection, end.far, node_id)


def _is_replaced(link: Link, node_id: str, replaced: set[tuple[str, EndDirection]]) -> bool:
    return (
        (link.connection_type, "out") in replaced and link.source == node_id
    ) or ((link.connection_type, "in") in replaced and link.target == node_id)


def _inserted(content: DiagramContent, node: Node, at: Slot | None) -> tuple[Node, ...]:
    """The nodes with `node` placed in its kind's order: after a node, at an index, or last."""
    same_kind = [other.id for other in content.nodes if other.kind == node.kind]
    match at:
        case After(node=anchor) if anchor in same_kind:
            position = same_kind.index(anchor) + 1
        case AtIndex(index=index):
            position = max(0, min(index, len(same_kind)))
        case _:
            position = len(same_kind)
    if position < len(same_kind):
        before = same_kind[position]
        return tuple(
            item for other in content.nodes for item in ((node, other) if other.id == before else (other,))
        )
    last = same_kind[-1] if same_kind else None
    if last is None:
        return (*content.nodes, node)
    return tuple(item for other in content.nodes for item in ((other, node) if other.id == last else (other,)))
