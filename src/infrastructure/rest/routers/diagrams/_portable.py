"""A stored diagram as a portable file: one HTML document that reads without a backend.

Any reader of the diagram may make one, and every one is recorded: the operation is `recorded` in the
catalog, so the decision log keeps each export by name, as it keeps a write, rather than counting it with
the reads. The file leaves every control the product has, which is why the record is made before it leaves.

What may leave is decided before anything is drawn: a diagram type the portable allow-list does not name is
refused, and so is a diagram stating a classification above what the reader may take out. The picture is the
one every image path produces (`diagram_svg`, with no lens — the stored diagram, never a picture the client
sends, so signal-styled output cannot enter one), rebuilt for the file (`portable_picture`).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.viewpoints.diagram_reading_lens import ReadingLens
from src.config.settings import portable_file_names_exporter
from src.domain.assurance.classification import is_publishable
from src.domain.clock import utc_now_iso
from src.domain.diagrams.portable_reading import PORTABLE_DIAGRAM_TYPES, PortableStamp, is_portable
from src.domain.ontology_representation.artifact_types import DiagramRecord
from src.infrastructure.icons.svg_sanitiser import SvgRefusedError
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.picture_reading.portable_export import portable_reading
from src.infrastructure.picture_reading.portable_file import ReaderNotBuilt, portable_file, reader_bundle
from src.infrastructure.picture_reading.portable_picture import portable_picture
from src.infrastructure.product_version import product_version
from src.infrastructure.rest.dependencies import (
    access_dependency,
    decision_entry_of,
    principal_of,
    runtime_catalogs_dependency,
)
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers._openapi import READ_RESPONSES, TAG_DIAGRAMS, error_response, media_response
from src.infrastructure.rest.routers.diagrams._serving import diagram_svg, reader_exposure_policy
from src.infrastructure.rest.routers.picture_reads import diagram_read, picture_sources
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file

router = APIRouter()

_REFUSALS: dict[int | str, dict[str, Any]] = {
    403: error_response("The diagram states a classification above what the reader may take out"),
    422: error_response("The diagram's type is not one a portable file may be made of"),
    503: error_response("The portable reader is not built on this server"),
}


@router.get(
    "/api/diagrams/{artifact_id}/portable", tags=[TAG_DIAGRAMS],
    summary="Export a diagram as a portable file that reads without a backend",
    response_class=Response,
    responses={**READ_RESPONSES, **_REFUSALS, **media_response("text/html", "The portable file, as an attachment")},
)
def export_portable_diagram(
    artifact_id: str,
    request: Request,
    catalogs: RuntimeCatalogs = Depends(runtime_catalogs_dependency),
    access: AccessRuntime = Depends(access_dependency),
) -> Response:
    """One HTML file holding the diagram's picture, the names, types, summaries and attributes of what it
    draws, the relations it draws with what the diagram page shows of a selected one, and the reader: select an
    element and see what it reaches along those relations, or a relation and read it. The file carries its own
    content security policy; it fetches nothing.

    The file's foot and metadata say when it was made, from which repository and by which version of the
    product, and its metadata names the decision-log entry recording the export. Where accounts are served and
    the deployment names exporters (`exchange.portable_file_names_exporter`), the foot names the exporter by
    display name.

    Refused for a diagram type the allow-list does not name (ArchiMate and C4 views, sequence, activity and
    data-type diagrams are exported), and for a diagram stating a classification the reader may not take out.
    """
    record = s.get_repo().get_diagram(artifact_id)
    if record is None:
        raise HTTPException(404, f"Diagram '{artifact_id}' not found")
    kind = catalogs.diagram_types.find_diagram_type(record.diagram_type)
    statement = kind.portable_contents if kind is not None else None
    if not is_portable(record.diagram_type, statement):
        raise HTTPException(422, (
            f"A diagram of type '{record.diagram_type}' is not exported as a portable file; "
            f"the types that are: {', '.join(sorted(PORTABLE_DIAGRAM_TYPES))}"
        ))
    classification = _stated_classification(record)
    if not _may_take_out(classification):
        raise HTTPException(403, "The diagram's classification is above what you may take out of the product")
    try:
        bundle = reader_bundle()
    except ReaderNotBuilt as missing:
        raise HTTPException(503, str(missing)) from missing
    try:
        picture = portable_picture(diagram_svg(artifact_id, ReadingLens(), catalogs))
    except SvgRefusedError as refused:
        raise HTTPException(500, f"The picture could not be rebuilt for a portable file: {refused}") from refused
    puml = record.path.read_text(encoding="utf-8")
    stated = diagram_read(artifact_id, catalogs).get("diagram_entities")
    diagram_entities: dict[str, object] = stated if isinstance(stated, dict) else {}
    reading = portable_reading(
        picture_sources(catalogs), record, puml,
        statement=statement, offer=kind.reading if kind is not None else None,
        diagram_entities=diagram_entities, classification=classification,
        stamp=_stamp(request, access),
    )
    return Response(
        content=portable_file(reading, picture, bundle),
        media_type="text/html",
        headers={
            "Content-Disposition": f'attachment; filename="{artifact_id}.html"',
            "Cache-Control": "no-store",
        },
    )


def _stamp(request: Request, access: AccessRuntime) -> PortableStamp:
    principal = principal_of(request)
    served = _served.current()
    return PortableStamp(
        exported_at=utc_now_iso(),
        source=served.name if served is not None else "this installation",
        product_version=product_version(),
        exported_by=(
            access.display_name_of(principal)
            if principal is not None and portable_file_names_exporter() else None
        ),
        decision_entry=decision_entry_of(request),
    )


def _stated_classification(record: DiagramRecord) -> str | None:
    stated = parse_diagram_file(record.path).frontmatter.get("tlp")
    return stated if isinstance(stated, str) and stated.strip() else None


def _may_take_out(classification: str | None) -> bool:
    """Publishable content always; anything above only while the store is open and the reader's ceiling admits it."""
    if classification is None or is_publishable(classification):
        return True
    policy = reader_exposure_policy()
    return policy is not None and policy.check_locked() is None and policy.admits(classification)
