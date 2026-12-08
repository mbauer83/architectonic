"""What deleting a relation from the model answers: the write's result, and the diagrams it redraws.

The deletion takes the relation out of every diagram that draws it, in the same write
(`connection_delete`). A caller needs to know which, before and after: a dry run names them, and a
committed deletion that redrew any answers them, which a 204 would not. A deletion no diagram drew has
nothing to add, and says nothing.
"""

from __future__ import annotations

from typing import Any

from fastapi import Response, status
from pydantic import BaseModel, ConfigDict

from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import WriteResultResponse
from src.infrastructure.write.artifact_write import ConnectionRemovalResult


class RedrawnDiagramResponse(BaseModel):
    """A diagram the deletion takes the relation out of."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: str
    name: str


class ConnectionRemovalResponse(WriteResultResponse):
    """The mutation envelope, and the diagrams that draw the relation and are redrawn without it."""

    redrawn_diagrams: list[RedrawnDiagramResponse]


#: The 200 a relation's deletion answers.
CONNECTION_REMOVAL_WITH_RESULT = (
    "Dry-run plan, nothing removed, naming the diagrams the deletion would redraw; or a committed deletion "
    "that redrew diagrams or carries warnings, naming them"
)


def connection_removal_answer(
    result: ConnectionRemovalResult, response: Response, *, dry_run: bool,
) -> dict[str, Any] | None:
    """The body of a relation deletion's answer, setting its status: 200 with the result, or 204 with none."""
    if dry_run or result.warnings or result.redrawn_diagrams:
        response.status_code = status.HTTP_200_OK
        return {
            **s.write_result_to_dict(result),
            "redrawn_diagrams": [
                {"artifact_id": diagram.artifact_id, "name": diagram.name} for diagram in result.redrawn_diagrams
            ],
        }
    response.status_code = status.HTTP_204_NO_CONTENT
    return None
