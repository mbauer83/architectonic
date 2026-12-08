"""Whether a sync may redraw a diagram's body: the ownership question every regenerating write asks.

A sync regenerates the body of a diagram the model reconciles. It used to keep a body only where the diagram
said `manual-layout`, so a body drawn by hand and never marked — a box, a further drawing, a turned picture —
was regenerated and what the hand drew was gone. It now asks `written_by_hand`, as the edit and replacement
paths do, and keeps such a body as written.

What the sync takes out because the model no longer holds it is not the hand's. The body generated now cannot
draw a relation the model has deleted, and places what is left as that model does, so the question is asked of
the body generated before the loss: the relations the diagram recorded and the model no longer holds are drawn
again, as their ids state them. Where elements are gone, the declarations that resolve to nothing are theirs.
Otherwise every deletion would leave every generated picture that drew it kept as drawn.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.artifact_id import MalformedArtifactIdError, connection_id_as_written
from src.domain.ontology_representation.artifact_types import ConnectionRecord

from ._sync_helpers import LookupStore
from .parse_existing import ParsedDiagram

if TYPE_CHECKING:
    from src.infrastructure.diagram_body_ownership import HandWrittenBody


def _relations_gone(store: LookupStore, removed_connection_ids: list[str]) -> tuple[ConnectionRecord, ...]:
    """Each relation the diagram recorded that the model no longer holds, as its id states it, between the
    elements it names as the model holds them; one whose end is gone too is not drawn again."""
    found: list[ConnectionRecord] = []
    for removed in removed_connection_ids:
        try:
            source, target, kind = connection_id_as_written(removed)
        except MalformedArtifactIdError:
            continue
        ends = store.get_entity(source), store.get_entity(target)
        if ends[0] is not None and ends[1] is not None:
            found.append(ConnectionRecord(
                artifact_id=removed, source=ends[0].artifact_id, target=ends[1].artifact_id, conn_type=kind,
                version="", status="", path=Path(), extra={}, content_text="",
            ))
    return tuple(found)


def kept_by_hand(
    parsed: ParsedDiagram, *, store: LookupStore, repo_root: Path, verifier: ArtifactVerifier,
    removed_entity_ids: list[str], removed_connection_ids: list[str], unresolved_aliases: list[str],
) -> HandWrittenBody | None:
    """Why a sync keeps *parsed*'s body as written, or None where the body is the generator's to redraw.

    *removed_connection_ids* are the relations the diagram records that the model no longer holds; where
    elements are gone too (*removed_entity_ids*), the declarations that resolve to no element
    (*unresolved_aliases*) are theirs."""
    from src.infrastructure.diagram_body_ownership import ModelNoLongerHolds, written_by_hand  # noqa: PLC0415

    gone = ModelNoLongerHolds(
        relations=_relations_gone(store, removed_connection_ids),
        elements=frozenset(unresolved_aliases) if removed_entity_ids else frozenset(),
    )
    return written_by_hand(
        parsed.frontmatter, parsed.puml_body, repo=store, repo_root=repo_root,
        diagram_types=verifier.runtime_catalogs.diagram_types, gone=gone,
    )


def not_redrawn(why: HandWrittenBody) -> str:
    """What a sync answers for a body it kept: that it did not redraw it, and what the hand drew."""
    if why.manual_layout:
        return "manual-layout: body kept verbatim; bindings reconciled only"
    return f"drawn by hand, so not redrawn: {why.listed()}. Body kept verbatim; bindings reconciled only"
