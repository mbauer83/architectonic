"""The picture a canvas session would save: a stored diagram with its unsaved part commands applied (plan §3.6).

A canvas over a type whose order is its layout redraws after every step; it reads its places from this answer.
Nothing is written. A command the type's rules refuse is answered as `refusal`, not as an error: the session asked
what Save would do, and that is the answer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._issue_serialization import told_answer
from src.infrastructure.diagram_layout_reconciliation import LayoutChange
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.diagram_part_preview import PartsCandidate, previewed_parts
from src.infrastructure.diagram_part_wire import DiagramPartCommand
from src.infrastructure.rest.contracts.diagram_parts import DiagramPartsPreviewResponse
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._failures import rejected_input
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_DIAGRAMS, WRITE_RESPONSES

router = APIRouter()


class DiagramPartsCandidateBody(BaseModel):
    """A step the session might take next, judged on top of it before it is chosen (AC-17)."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(description="What the candidate's judgement is returned under.")
    commands: list[DiagramPartCommand] = Field(description="The candidate step's part commands, applied in order.")


class DiagramPartsLayoutBody(BaseModel):
    """Where the session has put things, for a type laid out on the canvas (as Save sends it)."""

    model_config = ConfigDict(extra="forbid")

    patch: LayoutPatch | None = Field(None, description="The layout entries the session changed, by layout key.")
    automatic: bool = Field(False, description=(
        "The stored layout set aside: the diagram returned to automatic layout, the patch taken over from it."))


class DiagramPartsPreviewBody(BaseModel):
    """The session's part commands, in order, and the membership the diagram is drawn with (as Save sends it)."""

    model_config = ConfigDict(extra="forbid")

    commands: list[DiagramPartCommand] = Field(description="The session's part commands, applied in order.")
    entity_ids: list[str] = Field(default_factory=list, description="The model elements the diagram draws.")
    connection_ids: list[str] = Field(default_factory=list, description="The model relations the diagram draws.")
    candidates: list[DiagramPartsCandidateBody] = Field(
        default_factory=list,
        description="Steps the session might take next, each judged on top of it: refused, or the findings it adds.")
    layout: DiagramPartsLayoutBody | None = Field(None, description=(
        "For a type laid out on the canvas: the session's layout changes, drawn as Save would store them. Absent, "
        "the stored layout is drawn, with what the commands add placed beside its neighbours."))


@router.post(
    "/api/diagrams/{artifact_id}/parts/preview", tags=[TAG_DIAGRAMS],
    summary="Draw a stored diagram with unsaved part commands applied", response_model=DiagramPartsPreviewResponse,
    responses={**READ_RESPONSES, **WRITE_RESPONSES},
)
def preview_diagram_parts(
    artifact_id: str, body: DiagramPartsPreviewBody,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    root = s.maybe_engagement_root()
    if root is None:
        raise HTTPException(500, "Repository not initialized")
    repo = s.get_repo()
    record = repo.get_diagram(artifact_id)
    if record is None:
        raise HTTPException(404, f"Diagram not found: {artifact_id!r}")
    module = catalogs.diagram_types.find_diagram_type(record.diagram_type)
    if module is None or module.structure.arrangement is None:
        raise rejected_input(f"A diagram of type {record.diagram_type!r} takes no part commands", field="commands")
    preview = previewed_parts(
        body.commands, artifact_id=artifact_id, stored_path=Path(record.path), module=module, name=record.name,
        membership=(body.entity_ids, body.connection_ids), repo=repo, repo_root=root,
        candidates=[PartsCandidate(one.key, one.commands) for one in body.candidates], catalogs=catalogs,
        layout=None if body.layout is None else LayoutChange(
            body.layout.patch.stated() if body.layout.patch is not None else {}, automatic=body.layout.automatic),
    )
    return told_answer(preview, s.configured_roots())
