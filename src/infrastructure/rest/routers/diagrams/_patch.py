"""Patch a stored diagram: the parts, members and bindings the body names, the rest as stored.

`PUT /api/diagrams/{id}` states a diagram whole; this states a delta, and is the address of what MCP's
`artifact_patch_diagram` does (`diagram_patch.patch_diagram`, the one application of a patch).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.application.modeling.diagram_revision import DiagramChanged
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.diagrams.layout.layout_patch import LayoutConflict
from src.infrastructure.diagram_body_ownership import BodyWrittenByHand
from src.infrastructure.diagram_composition import CompositionRefused
from src.infrastructure.diagram_patch import DiagramNotStored, DiagramPatch, DiagramPatchRefused, patch_diagram
from src.infrastructure.rest.dependencies import runtime_catalogs_dependency
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._failures import rejected_input
from src.infrastructure.rest.routers._openapi import TAG_DIAGRAMS, WRITE_RESPONSES, WriteResultResponse
from src.infrastructure.rest.routers.diagrams._drawn_by_hand import drawn_by_hand
from src.infrastructure.rest.routers.diagrams._write_responses import DETAIL_RESPONSES

router = APIRouter(responses=WRITE_RESPONSES)


class DiagramPatchResponse(WriteResultResponse):
    """What a patch wrote, and the relations it took off the diagram with an element it was asked to remove."""

    removed_connection_ids: list[str]


@router.patch("/api/diagrams/{artifact_id}", tags=[TAG_DIAGRAMS], summary="Change part of a diagram",
    response_model=DiagramPatchResponse, responses=DETAIL_RESPONSES)
def patch_diagram_gui(artifact_id: str, body: DiagramPatch,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
) -> dict[str, Any]:
    """Each field of the body is a delta over the stored diagram; what none names is kept. A dry run answers
    the refusals and the content the write would store, and writes nothing. A `base_revision` the diagram no
    longer has is refused as a replacement over one is (409). With `layout_patch` or `layout_automatic` it is
    the save of a canvas session: the parts and where they were put, in one write."""
    root, _, verifier = s.get_write_deps(catalogs)
    repo = s.get_repo()
    try:
        patched = s.authorized_write(
            "diagrams_patch_diagram", patch_diagram, artifact_id, body, root=root, catalogs=catalogs, store=repo,
            verifier=verifier, clear_repo_caches=s.clear_caches, served=repo,
        )
    except (LayoutConflict, DiagramChanged) as conflict:
        raise HTTPException(409, str(conflict)) from conflict
    except DiagramNotStored as missing:
        raise HTTPException(404, str(missing)) from missing
    except BodyWrittenByHand as refused:
        raise drawn_by_hand(refused) from refused
    except (DiagramPatchRefused, CompositionRefused) as refused:
        raise rejected_input(str(refused), field=refused.field) from refused
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {**s.write_result_to_dict(patched.written), "removed_connection_ids": patched.removed_connection_ids}
