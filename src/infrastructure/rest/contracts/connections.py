"""Response contracts for the connection surface.

A connection's identity is the single-segment composite ``{src}---{tgt}@@{type}`` — the same string
the read surface emits as ``artifact_id`` — so it is path-addressable like any other resource
without inventing an id for it.

Endpoint names, types and scopes ride along with each row rather than being looked up per
connection: every surface that lists connections renders both ends, and a client resolving them
itself would issue one request per row against data the server already had in hand.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from src.infrastructure.rest.contracts.paging import PageBody, PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class ConnectionSummary(Closed):
    """One connection, with both endpoints resolved.

    ``gar_artifact_id`` appears only when the target was reached through a global-artifact
    reference: ``target`` is then the enterprise entity the reference stands for, and this is the
    reference itself — a client that needs to edit the proxy rather than the referent needs both.

    ``relationship_standing`` says how the ontology regards the relationship between the two ends'
    types: ``direct``, or ``derived`` — one that stands for a chain of direct relationships and that
    the ontology lets a model store. Null where the ontology classifies it as neither, as for a
    relation a diagram type owns.
    """

    artifact_id: str
    source: str
    target: str
    conn_type: str
    version: str
    status: str
    content_text: str
    associated_entities: list[str]
    src_multiplicity: str | None = None
    tgt_multiplicity: str | None = None
    specializations: list[str] = []
    metadata: dict[str, Any] = {}
    source_name: str
    target_name: str
    gar_artifact_id: str | None = None
    relationship_standing: Literal["direct", "derived"] | None = None


class ConnectionListResponse(PageEnvelope):
    """One page of the connections matching the filters, by artifact id.

    A row carries no file path: it is machine-local, and the connection read describes the file.
    """

    items: list[ConnectionSummary]


class ConnectionsAmongRequest(PageBody):
    """The entity set for an induced subgraph, with optional paging."""

    entity_ids: list[str] = Field(description="Entity identifiers to look within. Unknown identifiers match nothing.")


class BrokenReferenceAction(Closed):
    """One remedial action the cleanup would take, or took."""

    action: str
    path: str = Field(description="POSIX path relative to the repository that contains the artifact.")
    artifact_id: str | None = None
    detail: str | None = None


class ReferenceAwaitingTakeBack(Closed):
    """A reference the cleanup left alone: a rejected promotion can still be taken back from it."""

    reference_id: str
    notice_id: str = Field(description="The notice whose take-back restores the promoted artifact.")
    notice_shown: bool = Field(
        description="Whether the notice is still shown. A dismissed or expired notice is taken back the same way.",
    )
    restore_from: str = Field(description="Where the take-back restores the artifact from, and by which notice.")


class BrokenReferenceCleanupResponse(Closed):
    """What the cleanup found, and what it did about it.

    A global-artifact reference is broken when the enterprise entity it points to no longer exists.
    ``dry_run`` is echoed rather than assumed: the same body shape reports a plan and a result, and
    a caller reading a plan as a result would believe files had changed.
    """

    dry_run: bool
    broken_grfs: list[str]
    awaiting_take_back: list[ReferenceAwaitingTakeBack] = Field(
        description="References that resolve to nothing the enterprise holds and are kept: each stands for a "
        "rejected promotion not taken back, its notice shown or not. None of them is in `broken_grfs`.",
    )
    actions: list[BrokenReferenceAction]
    executed: bool
    errors: list[str]
    enterprise_behind: int | None = Field(
        description="Commits the enterprise checkout is behind its remote, as last fetched; null where it tracks "
        "none. A cleanup is refused (409), its dry run too, while the checkout is behind: a reference to what "
        "only the remote holds reads as broken until the checkout is brought up to it.",
    )
