"""Unlock-gated writes that record *about* the graph rather than changing its shape.

Split out of ``_assurance_write`` when that file crossed the 350-line limit, along a seam that was
already drawn in its section headings. Neither operation here adds or removes a node or an edge:

* sealing a **baseline** fixes a claim about the audit log — the sequence it reached and the hash it
  hashed to — so that anyone can re-verify it later without trusting this system's word;
* registering an **architecture reference** binds an assurance node to a model element, which is a
  statement about something outside the store entirely. Removing one, and moving the references of a
  replaced element to the element that replaced it, are the other two things a reference can take.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from src.application.assurance import arch_reference_changes as reference_changes
from src.application.assurance import mutations as mutations
from src.application.assurance.exposure import Visible, exposure_policy_of
from src.infrastructure.assurance.architecture_basis import shared_artifact_lookup
from src.infrastructure.assurance.write_serialization import run_write
from src.infrastructure.mcp.assurance_mcp.context import get_assurance_context
from src.infrastructure.rest.contracts.assurance_queries import (
    AssuranceArchRefRegisteredResponse,
    AssuranceArchRefsRetargetedResponse,
    AssuranceBaselineSealedResponse,
)
from src.infrastructure.rest.routers._openapi import TAG_ASSURANCE_STORE
from src.infrastructure.rest.routers.assurance._http import deleted
from src.infrastructure.rest.routers.assurance._write import (
    _NO_STORE,
    RegisterArchRefBody,
    SealBaselineBody,
    _locked,
    _not_found,
    _translate,
)

archive_router = APIRouter(tags=[TAG_ASSURANCE_STORE])


# ── Baselines ─────────────────────────────────────────────────────────────────


@archive_router.post("/api/assurance/baselines", status_code=200,
    response_model=AssuranceBaselineSealedResponse)
def seal_baseline(body: SealBaselineBody) -> JSONResponse:
    """Sealing *is* creating a baseline, so it posts to the collection rather than naming the act
    in a trailing segment: there is no other way to make one, and no baseline to seal beforehand.

    A baseline sealed for an analysis the caller may not see — of another engagement, or above their
    clearance — is refused as one sealed for an analysis that does not exist (404), as node creation is.
    """
    ctx = get_assurance_context()
    if not ctx.is_available():
        raise _locked()
    if body.analysis_id is not None and not isinstance(
        exposure_policy_of(ctx).apply_analysis(ctx.store.get_analysis(body.analysis_id)), Visible,
    ):
        raise _not_found(body.analysis_id)
    result = run_write(lambda: ctx.archive.seal_baseline(notes=body.notes, analysis_id=body.analysis_id))
    AssuranceBaselineSealedResponse.model_validate(result)
    return JSONResponse(content=result, headers={"Cache-Control": _NO_STORE})  # type: ignore[arg-type]


# ── Architecture references ────────────────────────────────────────────────────


@archive_router.post("/api/assurance/arch-refs", status_code=200,
    response_model=AssuranceArchRefRegisteredResponse)
def register_arch_ref(body: RegisterArchRefBody) -> JSONResponse:
    ctx = get_assurance_context()
    return _translate(run_write(lambda: mutations.register_arch_ref(
        ctx.store, ctx.archive,
        assurance_node_id=body.assurance_node_id,
        arch_artifact_id=body.arch_artifact_id,
        ref_type=body.ref_type,
        elements=shared_artifact_lookup(),
    )), AssuranceArchRefRegisteredResponse)


@archive_router.delete("/api/assurance/arch-refs", status_code=204, response_model=None)
def remove_arch_ref(
    assurance_node_id: str = Query(description="The assurance node that holds the reference."),
    arch_artifact_id: str = Query(description="The architecture artifact the reference names."),
    ref_type: str = Query(description="The kind of reference, as it was registered."),
) -> Response:
    """Remove one reference, named by the three values it was registered with.

    Addressed on the collection with the three in the query rather than as path segments: an artifact
    id is not always one path segment — a reference to a node of a diagram carries a `/` — and the
    three together are the reference's only identity. A reference the node does not hold, and a node
    the caller may not see, are both answered as not found (404).
    """
    ctx = get_assurance_context()
    return deleted(_translate(run_write(lambda: reference_changes.remove_arch_ref(
        ctx.store, ctx.archive,
        assurance_node_id=assurance_node_id, arch_artifact_id=arch_artifact_id, ref_type=ref_type,
    ))))


class RetargetArchRefsBody(BaseModel):
    """The element references are moved from, the one they are moved to, and whether to only preview."""

    model_config = ConfigDict(extra="forbid")

    from_arch_artifact_id: str
    to_arch_artifact_id: str
    dry_run: bool = True


@archive_router.post("/api/assurance/arch-refs/retarget", status_code=200,
    response_model=AssuranceArchRefsRetargetedResponse)
def retarget_arch_refs(body: RetargetArchRefsBody) -> JSONResponse:
    """Move every reference the caller can change from one architecture element to another.

    For an element that was merged into another: the element moved from need not exist any more, the
    one moved to must (422 on `to_arch_artifact_id` otherwise). `dry_run`, the default, answers what
    would move and changes nothing.
    """
    ctx = get_assurance_context()
    return _translate(run_write(lambda: reference_changes.retarget_arch_refs(
        ctx.store, ctx.archive,
        from_arch_artifact_id=body.from_arch_artifact_id, to_arch_artifact_id=body.to_arch_artifact_id,
        dry_run=body.dry_run, elements=shared_artifact_lookup(),
    )), AssuranceArchRefsRetargetedResponse)
