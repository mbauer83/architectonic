"""The part commands as a canvas save carries them: `diagram.part.*` and `diagram.subpart.*` in `commands`.

One wire form for REST (`PUT /api/diagrams/{id}`) and MCP (`artifact_replace_diagram`), each read into
the domain's own command (`src.domain.diagrams.structure.commands`), which is the one vocabulary for
changing a diagram's own content (plan §3.6). Ids are the caller's — a new node, a new connection —
as a model command's proposed element id is: applying a command stays a pure function of what it says.
Every one of them is the catalog operation `diagram.compose`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.diagrams.structure.commands import (
    After,
    AtIndex,
    ConnectParts,
    CreatePart,
    CreateSubpart,
    DisconnectParts,
    EditPart,
    EditSubpart,
    EndLink,
    MovePart,
    MoveSubpart,
    PartCommand,
    RemovePart,
    RemoveSubpart,
    Slot,
)
from src.domain.diagrams.structure.deletion import (
    ClearReferences,
    KeepArm,
    MoveHeldTo,
    RemoveArms,
    Resolution,
    ResolutionName,
    RetargetReferences,
)


class _Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PartEnd(_Wire):
    """A connection the command gives its node: of `connection`, to (`out`) or from (`in`) `node`, id `link`."""

    connection: str
    node: str
    link: str
    direction: Literal["out", "in"] = "out"

    def end(self) -> EndLink:
        return EndLink(self.connection, self.node, self.link, self.direction)


class PartSlot(_Wire):
    """Where in its kind's order: directly `after` a node, or at `index`. State one."""

    after: str | None = None
    index: int | None = None

    @model_validator(mode="after")
    def _one(self) -> PartSlot:
        if (self.after is None) == (self.index is None):
            raise ValueError("A slot states exactly one of after or index.")
        return self

    def slot(self) -> Slot:
        return After(self.after) if self.after is not None else AtIndex(int(self.index or 0))


class PartResolution(_Wire):
    """The author's answer to a deletion that waited for one, by the name the refusal offered it under.

    `move-held` moves what a container holds `to` another (Q1); `clear-references` empties what named the
    node and `retarget-references` points it `to` another (Q10); `keep-arm` keeps the arm whose first
    connection is `to` inline and `remove-arms` removes them all (Q7).
    """

    choice: ResolutionName
    to: str | None = None

    @model_validator(mode="after")
    def _target(self) -> PartResolution:
        needs = self.choice in ("move-held", "retarget-references", "keep-arm")
        if needs != (self.to is not None):
            raise ValueError(f"'{self.choice}' {'names' if needs else 'takes no'} a node in to.")
        return self

    def resolution(self) -> Resolution:
        to = str(self.to)
        match self.choice:
            case "move-held":
                return MoveHeldTo(to)
            case "clear-references":
                return ClearReferences()
            case "retarget-references":
                return RetargetReferences(to)
            case "keep-arm":
                return KeepArm(to)
            case "remove-arms":
                return RemoveArms()


class CreatePartCommand(_Wire):
    op: Literal["diagram.part.create"]
    node: str
    kind: str
    fields: dict[str, Any] = Field(default_factory=dict)
    ends: list[PartEnd] = Field(default_factory=list)
    at: PartSlot | None = None

    def command(self) -> PartCommand:
        return CreatePart(self.node, self.kind, dict(self.fields), tuple(end.end() for end in self.ends),
                          self.at.slot() if self.at is not None else None)


class EditPartCommand(_Wire):
    """Set `fields` on a node or a connection; a field given as null is removed."""

    op: Literal["diagram.part.edit"]
    node: str
    fields: dict[str, Any]

    def command(self) -> PartCommand:
        return EditPart(self.node, dict(self.fields))


class RemovePartCommand(_Wire):
    op: Literal["diagram.part.remove"]
    node: str
    resolution: PartResolution | None = None

    def command(self) -> PartCommand:
        return RemovePart(self.node, self.resolution.resolution() if self.resolution is not None else None)


class MovePartCommand(_Wire):
    """Reorder a node (`at`), re-point its connections (`ends`: a lane, a message's sender), or both."""

    op: Literal["diagram.part.move"]
    node: str
    at: PartSlot | None = None
    ends: list[PartEnd] = Field(default_factory=list)

    def command(self) -> PartCommand:
        return MovePart(self.node, self.at.slot() if self.at is not None else None,
                        tuple(end.end() for end in self.ends))


class ConnectPartsCommand(_Wire):
    op: Literal["diagram.part.connect"]
    link: str
    connection: str
    source: str
    target: str
    fields: dict[str, Any] = Field(default_factory=dict)

    def command(self) -> PartCommand:
        return ConnectParts(self.link, self.connection, self.source, self.target, dict(self.fields))


class DisconnectPartsCommand(_Wire):
    op: Literal["diagram.part.disconnect"]
    link: str

    def command(self) -> PartCommand:
        return DisconnectParts(self.link)


class CreateSubpartCommand(_Wire):
    """Add `item` to a node's `collection`: an attribute's mapping, a literal's value."""

    op: Literal["diagram.subpart.create"]
    node: str
    collection: str
    item: dict[str, Any] | str
    at: int | None = None

    def command(self) -> PartCommand:
        return CreateSubpart(self.node, self.collection, self.item, self.at)


class EditSubpartCommand(_Wire):
    """Set `fields` on the part `part` names — its id, or its value in a list of plain values."""

    op: Literal["diagram.subpart.edit"]
    node: str
    collection: str
    part: str
    fields: dict[str, Any]

    def command(self) -> PartCommand:
        return EditSubpart(self.node, self.collection, self.part, dict(self.fields))


class RemoveSubpartCommand(_Wire):
    op: Literal["diagram.subpart.remove"]
    node: str
    collection: str
    part: str

    def command(self) -> PartCommand:
        return RemoveSubpart(self.node, self.collection, self.part)


class MoveSubpartCommand(_Wire):
    op: Literal["diagram.subpart.move"]
    node: str
    collection: str
    part: str
    to_index: int

    def command(self) -> PartCommand:
        return MoveSubpart(self.node, self.collection, self.part, self.to_index)


type DiagramPartCommand = Annotated[
    CreatePartCommand | EditPartCommand | RemovePartCommand | MovePartCommand | ConnectPartsCommand
    | DisconnectPartsCommand | CreateSubpartCommand | EditSubpartCommand | RemoveSubpartCommand
    | MoveSubpartCommand,
    Field(discriminator="op"),
]
#: Every wire part command, for an `isinstance` that separates them from the model commands of a save.
PART_COMMANDS = (
    CreatePartCommand, EditPartCommand, RemovePartCommand, MovePartCommand, ConnectPartsCommand,
    DisconnectPartsCommand, CreateSubpartCommand, EditSubpartCommand, RemoveSubpartCommand, MoveSubpartCommand,
)
