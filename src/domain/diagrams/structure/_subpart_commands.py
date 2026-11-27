"""The structural change each subpart command makes to a node's part collection.

A part is named by its `id`, or — in a collection of plain values, like an enumeration's literals —
by its value. Removing a part also takes it out of whatever the node's own references name it in
(an attribute leaves the identity and unique keys that listed it, Q10), and says so.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.diagrams.structure._node_commands import Unstated, merged_fields
from src.domain.diagrams.structure.commands import CreateSubpart, EditSubpart, MoveSubpart, RemoveSubpart
from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.declaration import StructureDeclaration
from src.domain.diagrams.structure.facets import Parts, Reference
from src.domain.diagrams.structure.paths import items_at, rewrite_at, values_at

type SubpartCommand = CreateSubpart | EditSubpart | RemoveSubpart | MoveSubpart
#: The changed content and what it did beyond the change itself, for the author to read.
type Changed = tuple[DiagramContent, tuple[str, ...]]


def apply_subpart(
    content: DiagramContent, declaration: StructureDeclaration, command: SubpartCommand,
) -> Changed | Unstated:
    node = content.node(command.node_id)
    if node is None:
        return ("reference", f"'{command.node_id}' is not on the diagram", (command.node_id,))
    if not any(parts.kind == node.kind and parts.collection == command.collection
               for parts in declaration.of_type(Parts)):
        return ("parts", f"a {node.kind} holds no {command.collection}", (node.id,))
    items = list(items_at(node.fields, command.collection))
    match command:
        case CreateSubpart(item=item, at=at):
            position = len(items) if at is None else max(0, min(at, len(items)))
            return _with(content, node, command.collection, [*items[:position], item, *items[position:]]), ()
        case EditSubpart(part=part, fields=fields):
            index = _index(items, part)
            target = items[index] if index is not None else None
            if index is None or not isinstance(target, Mapping):
                return _no_part(node, command.collection, part)
            changed = [merged_fields(target, fields) if i == index else item for i, item in enumerate(items)]
            return _with(content, node, command.collection, changed), ()
        case RemoveSubpart(part=part):
            index = _index(items, part)
            if index is None:
                return _no_part(node, command.collection, part)
            return _removed(content, declaration, node, command.collection, part, items, index)
        case MoveSubpart(part=part, to_index=to_index):
            index = _index(items, part)
            if index is None:
                return _no_part(node, command.collection, part)
            moving = items.pop(index)
            items.insert(max(0, min(to_index, len(items))), moving)
            return _with(content, node, command.collection, items), ()


def _index(items: list[object], part: str) -> int | None:
    return next(
        (i for i, item in enumerate(items)
         if (isinstance(item, Mapping) and str(item.get("id")) == part) or item == part),
        None,
    )


def _no_part(node: Node, collection: str, part: str) -> Unstated:
    return ("reference", f"{node.kind} '{node.id}' has no {collection} '{part}'", (node.id,))


def _with(content: DiagramContent, node: Node, collection: str, items: list[object]) -> DiagramContent:
    changed = node.with_fields({**node.fields, collection: items})
    return content.with_nodes(tuple(changed if other.id == node.id else other for other in content.nodes))


def _removed(
    content: DiagramContent, declaration: StructureDeclaration, node: Node, collection: str, part: str,
    items: list[object], index: int,
) -> Changed:
    fields: dict[str, object] = {**node.fields, collection: [item for i, item in enumerate(items) if i != index]}
    notices: list[str] = []
    for reference in declaration.of_type(Reference):
        if reference.kind != node.kind or reference.to_own_part != collection:
            continue
        if part in values_at(fields, reference.path):
            fields = rewrite_at(fields, reference.path, lambda value: None if value == part else value)
            notices.append(f"'{part}' was also removed from {reference.path} of {node.kind} '{node.id}'")
    changed = node.with_fields(fields)
    nodes = tuple(changed if other.id == node.id else other for other in content.nodes)
    return content.with_nodes(nodes), tuple(notices)
