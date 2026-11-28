"""The part commands: one vocabulary for changing a diagram's own content, on the canvas, REST and MCP.

`diagram.part.*` changes a node or connection, `diagram.subpart.*` a part inside a node (an
attribute, a literal). Each is a value here; `part_commands.apply_command` applies one. Ids are
given, never minted: allocation is the caller's, so applying a command stays a pure function.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from src.domain.diagrams.structure.deletion import Resolution
from src.domain.diagrams.structure.facets import EndDirection


@dataclass(frozen=True)
class EndLink:
    """A connection the command gives a node: of `connection`, to (or from) `far`, with id `link_id`."""

    connection: str
    far: str
    link_id: str
    direction: EndDirection = "out"


@dataclass(frozen=True)
class After:
    """Directly after `node` in its kind's order."""

    node: str


@dataclass(frozen=True)
class AtIndex:
    """At `index` in its kind's (or collection's) order; past the end means last."""

    index: int


type Slot = After | AtIndex


@dataclass(frozen=True)
class CreatePart:
    node_id: str
    kind: str
    fields: Mapping[str, object] = field(default_factory=dict)
    ends: tuple[EndLink, ...] = ()
    at: Slot | None = None


@dataclass(frozen=True)
class EditPart:
    """Set `fields` on a node or a connection; a field given as None is removed."""

    node_id: str
    fields: Mapping[str, object | None]


@dataclass(frozen=True)
class RemovePart:
    node_id: str
    resolution: Resolution | None = None


@dataclass(frozen=True)
class MovePart:
    """Reorder a node (`at`), re-point its connections (`ends`: a lane, a message's sender), or both."""

    node_id: str
    at: Slot | None = None
    ends: tuple[EndLink, ...] = ()


@dataclass(frozen=True)
class ConnectParts:
    link_id: str
    connection: str
    source: str
    target: str
    fields: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DisconnectParts:
    link_id: str


@dataclass(frozen=True)
class CreateSubpart:
    """Add `item` to a node's `collection` (an attribute mapping, a literal string)."""

    node_id: str
    collection: str
    item: object
    at: int | None = None


@dataclass(frozen=True)
class EditSubpart:
    """Set `fields` on the part `part` names — its `id`, or its value in a list of plain values."""

    node_id: str
    collection: str
    part: str
    fields: Mapping[str, object | None]


@dataclass(frozen=True)
class RemoveSubpart:
    node_id: str
    collection: str
    part: str


@dataclass(frozen=True)
class MoveSubpart:
    node_id: str
    collection: str
    part: str
    to_index: int


type PartCommand = (
    CreatePart | EditPart | RemovePart | MovePart | ConnectParts | DisconnectParts
    | CreateSubpart | EditSubpart | RemoveSubpart | MoveSubpart
)
