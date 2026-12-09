"""What a hand-drawn picture has that its generated picture would not — one wire shape, served by the
diagram read and carried by the refusal of a write that would give the picture up."""

from __future__ import annotations

from src.infrastructure.rest.contracts.wire_nulls import NullsOmitted


class HandDrawnRelationResponse(NullsOmitted):
    """A relation only a hand-drawn picture has: its two ends by name, and the model's type for it."""

    source: str
    target: str
    #: As a reader names it (`assignment`). Absent where the diagram's connections give the pair no one type.
    type: str | None = None


class HandDrawnResponse(NullsOmitted):
    """What a hand-drawn picture has that its generated picture would not, named as a reader sees it: boxes
    by their labels, elements by their names, relations by the names of their ends — never PlantUML aliases."""

    boxes: list[str]
    elements: list[str]
    relations: list[HandDrawnRelationResponse]
    #: A layout direction the picture states, `left to right`.
    directions: list[str]
