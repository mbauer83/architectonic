"""What a diagram type states a portable file of one of its diagrams may carry of its `diagram-entities`.

ArchiMate and C4 views draw model elements, and what their `diagram-entities` hold is drawn. A type that
keeps its own content there — steps, lifelines and messages, classifiers — keeps more than its picture
draws: a classifier's role, provenance and consistency rules, an attribute's notes, a note attached to
nothing. Such a type leaves as a portable file only through a statement of its own, made beside its
renderer, of what its picture draws; this module holds that statement's shape and applies it. It names no
type's vocabulary: the kinds and connection types are the type's to name.

The statement answers three things:

* **Which items are elements**, and which of their fields go with them: the fields the reader finds an
  item in the picture by (`mapped_by`), and the fields shown beside its name (`shown`), each one the
  picture draws. A kind the statement does not name leaves nothing beyond what the picture shows.
* **Which items the picture draws** (`draws`): a renderer may leave an item out, and what it leaves out
  is not in the file either.
* **Which relations the reach walks**: the type's own connection types the picture draws as relations,
  and the kinds it draws as an arrow from one element to another (a message between two lifelines).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

#: The key under which a diagram read serves the diagram's own connections beside its items.
CONNECTIONS_KEY = "_connections"

#: The fields of a diagram's own connection a file carries, where it carries one.
_CONNECTION_FIELDS = ("id", "conn_type", "source", "target")

#: Whether the picture draws *item* of *kind*, given the connection types leaving it.
DrawnTest = Callable[[str, Mapping[str, object], frozenset[str]], bool]


def _every_item(kind: str, item: Mapping[str, object], leaving: frozenset[str]) -> bool:
    del kind, item, leaving
    return True


@dataclass(frozen=True, slots=True)
class PortableKind:
    """How a file carries an item of one kind its picture draws as an element."""

    #: The fields the file's data carries of each item, for the reader to find it in the picture by.
    mapped_by: frozenset[str] = frozenset({"id"})
    #: The fields shown as the element's attributes: each one the picture draws.
    shown: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class DrawnArrow:
    """A kind drawn as an arrow from one element to another: the connection types naming its two ends."""

    kind: str
    sender: str
    receiver: str


@dataclass(frozen=True, slots=True)
class PortableContents:
    """A type's statement of what a portable file of one of its diagrams may carry."""

    elements: Mapping[str, PortableKind]
    relation_types: frozenset[str]
    arrows: tuple[DrawnArrow, ...] = ()
    draws: DrawnTest = field(default=_every_item)

    def drawn_items(self, diagram_entities: Mapping[str, object]) -> dict[str, tuple[str, Mapping[str, object]]]:
        """Each item of an element kind the picture draws, by its id within the diagram, with its kind."""
        leaving = _leaving(diagram_entities)
        return {
            str(item["id"]): (kind, item)
            for kind in self.elements
            for item in _items(diagram_entities.get(kind))
            if self.draws(kind, item, leaving.get(str(item["id"]), frozenset()))
        }

    def carried(self, diagram_entities: Mapping[str, object]) -> dict[str, object]:
        """What of *diagram_entities* the file's data carries: the drawn items' mapped fields, in their order,
        and the connections naming an arrow's ends."""
        drawn = self.drawn_items(diagram_entities)
        carried: dict[str, object] = {
            kind: [
                {name: item[name] for name in sorted(statement.mapped_by) if name in item}
                for item in _items(diagram_entities.get(kind)) if str(item["id"]) in drawn
            ]
            for kind, statement in self.elements.items() if kind in diagram_entities
        }
        ends = {arrow.sender for arrow in self.arrows} | {arrow.receiver for arrow in self.arrows}
        connections = [
            {name: link[name] for name in _CONNECTION_FIELDS}
            for link in _links(diagram_entities)
            if link["conn_type"] in ends and str(link["source"]) in drawn
        ]
        return {**carried, CONNECTIONS_KEY: connections} if connections else carried

    def arrow_ends(self, diagram_entities: Mapping[str, object]) -> list[tuple[str, str, str, str]]:
        """(kind, arrow id, sender id, receiver id) for each drawn arrow with both ends, ids within the diagram."""
        drawn = self.drawn_items(diagram_entities)
        ends: dict[tuple[str, str], str] = {
            (str(link["source"]), str(link["conn_type"])): str(link["target"]) for link in _links(diagram_entities)
        }
        return [
            (arrow.kind, local_id, sender, receiver)
            for arrow in self.arrows
            for local_id, (kind, _item) in drawn.items() if kind == arrow.kind
            if (sender := ends.get((local_id, arrow.sender))) and (receiver := ends.get((local_id, arrow.receiver)))
        ]

def _items(value: object) -> list[Mapping[str, object]]:
    return [item for item in value if isinstance(item, Mapping) and item.get("id")] if isinstance(value, list) else []


def _links(diagram_entities: Mapping[str, object]) -> list[Mapping[str, object]]:
    raw = diagram_entities.get(CONNECTIONS_KEY)
    return [link for link in raw if _is_link(link)] if isinstance(raw, list) else []


def _is_link(value: object) -> bool:
    return isinstance(value, Mapping) and all(
        isinstance(value.get(name), str) and value[name] for name in _CONNECTION_FIELDS
    )


def _leaving(diagram_entities: Mapping[str, object]) -> dict[str, frozenset[str]]:
    leaving: dict[str, set[str]] = {}
    for link in _links(diagram_entities):
        leaving.setdefault(str(link["source"]), set()).add(str(link["conn_type"]))
    return {source: frozenset(types) for source, types in leaving.items()}
