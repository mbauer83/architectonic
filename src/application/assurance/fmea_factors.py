"""Recording one factor judgement: validate, append a revision, audit it.

Follows the VEX assessment use case, because it is the same shape of act — an immutable,
attributable judgement about something the model already holds — and a second shape for it would
be a second thing to keep right.

Two departures, both deliberate. A judgement must name the node it is about, and that node must be
a failure mode: rating anything else is a category error the store cannot catch, since its foreign
key only knows the node exists. And every write appends to the audit archive, as any other
assurance mutation does, so a rating that later drives a priority band can be traced to who made it
and when.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass

from src.application.assurance.fmea_occurrence_evidence import FACT_KINDS
from src.application.assurance.legacy_invalid import PERMITTED_OPERATION, is_legacy_invalid
from src.application.assurance.ports import AssuranceArchive, ConfidentialAssuranceStore
from src.application.assurance.write_clearance import within_reach, writes_with_a_limited_view
from src.domain.assurance.fmea_factors import (
    OCCURRENCE,
    FactorValidationError,
    cited_basis_digest,
    is_grounded,
    validate_factor_assessment,
)

FAILURE_MODE_NODE_TYPE = "failure-mode"


@dataclass(frozen=True)
class RecordFactorRequest:
    node_id: str
    factor: str
    basis_digest: str
    value: str
    justification: str
    author: str
    cited_facts: Mapping[str, str] | None = None
    """For occurrence: the evidence rows the judgement rests on, each kind with the digest it was read with."""


@dataclass(frozen=True)
class FactorRecorded:
    node_id: str
    factor: str
    revision: int
    value: str
    created_at: str


@dataclass(frozen=True)
class FactorInvalid:
    errors: tuple[FactorValidationError, ...]


@dataclass(frozen=True)
class FactorNodeNotFound:
    node_id: str


@dataclass(frozen=True)
class FactorStoreLocked:
    pass


@dataclass(frozen=True)
class FactorLegacyInvalid:
    """The failure mode awaits provenance repair, so no judgement may be filed against it."""

    node_id: str
    permitted_operation: str = PERMITTED_OPERATION


FactorResult = (
    FactorRecorded | FactorInvalid | FactorNodeNotFound | FactorStoreLocked | FactorLegacyInvalid
)


def record_factor_assessment(
    request: RecordFactorRequest,
    *,
    store: ConfidentialAssuranceStore,
    archive: AssuranceArchive,
) -> FactorResult:
    """Append one factor revision for a failure mode, or report why it was not appended."""
    if not store.is_unlocked():
        return FactorStoreLocked()

    errors = list(validate_factor_assessment(
        request.factor, request.value, request.justification, request.author,
    ))
    errors.extend(_citation_errors(request))
    basis_digest = (
        cited_basis_digest(sorted(request.cited_facts or {}), request.cited_facts or {})
        if request.factor == OCCURRENCE else request.basis_digest
    )
    if request.factor != OCCURRENCE and not is_grounded(request.basis_digest):
        # Two ways to have no basis, failing in opposite directions. Absent leaves nothing to retire
        # the judgement, so it would apply forever — the behaviour keying it to a basis prevents.
        # `UNGROUNDED_BASIS` says the picture was never assembled, so the judgement is superseded the
        # moment a reader with the model looks at it, and applies never. Eleven were recorded that
        # way before the report distinguished the two.
        errors.append(FactorValidationError(
            field="basis_digest",
            message="a basis digest is required and must name a picture that was actually read: it "
                    "records the model this judgement was made against, and is what retires the "
                    "judgement when that model moves. A report assembled without the architecture "
                    "model offers no digest to record against — a judgement filed there could never "
                    "apply",
        ))
    if errors:
        return FactorInvalid(errors=tuple(errors))

    node = store.get_node(request.node_id)
    if node is None or not within_reach(node) or str(node.get("node_type")) != FAILURE_MODE_NODE_TYPE:
        # A failure mode the writer may not see is not there for them (`write_clearance`).
        return FactorNodeNotFound(request.node_id)
    if is_legacy_invalid(node):
        # A judgement is filed *by* an analysis against a failure mode that analysis owns. With no
        # provenance there is no owner, so there is nobody the judgement could be attributed to.
        return FactorLegacyInvalid(node_id=request.node_id)

    cited = None if request.factor != OCCURRENCE else sorted(request.cited_facts or {})
    row = store.write_fmea_assessment(
        node_id=request.node_id,
        factor=request.factor,
        basis_digest=basis_digest,
        value=request.value,
        justification=request.justification,
        author=request.author,
        cited_facts=None if cited is None else json.dumps(cited),
        limited_view=writes_with_a_limited_view(),
    )
    archive.append("FMEA_FACTOR_ASSESSED", node_id=request.node_id, payload={
        "factor": request.factor,
        "value": request.value,
        "revision": row["revision"],
        "basis_digest": basis_digest,
        "author": request.author,
        **({} if cited is None else {"cited_facts": cited}),
    })
    return FactorRecorded(
        node_id=request.node_id,
        factor=request.factor,
        revision=int(str(row["revision"])),
        value=request.value,
        created_at=str(row["created_at"]),
    )


def _citation_errors(request: RecordFactorRequest) -> list[FactorValidationError]:
    """An occurrence judgement names the rows it rests on, if any, and no digest; no other factor names any rows.

    Occurrence has no derived inputs, so what it rests on is what its author says: the evidence rows they
    ticked. Severity and detectability rest on their derivation, whose digest the caller states.
    """
    if request.factor != OCCURRENCE:
        return [] if not request.cited_facts else [FactorValidationError(
            field="cited_facts",
            message=f"only an occurrence judgement cites facts; a {request.factor} judgement rests on its derivation",
        )]
    if request.basis_digest.strip():
        return [FactorValidationError(
            field="basis_digest",
            message="an occurrence judgement is not recorded against a digest: name the evidence rows it rests "
                    "on in cited_facts, each kind with the digest it was read with, or none",
        )]
    if not request.cited_facts:
        return []
    unknown = sorted(set(request.cited_facts) - set(FACT_KINDS))
    return [] if not unknown else [FactorValidationError(
        field="cited_facts", message=f"unknown kind(s) of fact {', '.join(unknown)}; valid: {', '.join(FACT_KINDS)}",
    )]
