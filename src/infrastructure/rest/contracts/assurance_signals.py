"""Response contracts for the security-signal surface.

Every read here is anchored to one architecture artifact, so the anchor is a path segment and these
DTOs never repeat it. Each carries the *reason* it is empty rather than an empty body a caller has
to interpret: "no co-located signals store" and "this snapshot changed mid-evaluation" are different
answers, and only one of them is worth retrying.

``visibility_limited`` is declared, not optional. Exposure filtering runs before the count, so a caller
reading a list without knowing that its view may be partial would report a clean posture that is merely a
redacted one. It is a yes or no from the reader's ceiling and never a number: how many records a reader
cannot see is not theirs to know, and that another engagement holds any is not either.

The **rows** stay open where they carry a signal feed's own schema — a CycloneDX component, an OSV
finding, a VEX revision. Those vocabularies belong to the feeds, and re-declaring them here would
make this module the place every feed change has to be mirrored, dropping unmirrored fields in
transit. The response envelopes that contain them are closed, which is where the contract is.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.domain.assurance.vex_assessment import VexStatus
from src.infrastructure.rest.contracts.assurance_nodes import AssuranceNodeRecord
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.verification import AssuranceVerificationFinding
from src.infrastructure.rest.contracts.wire_shape import Closed


class _FeedShaped(BaseModel):
    """A row whose fields come from a security feed's schema rather than from this surface."""

    model_config = ConfigDict(extra="allow")


class SecurityComponentRecord(_FeedShaped):
    """One component of an active snapshot of the anchor, carrying the ``engagement`` of its snapshot: an element
    has an active snapshot per engagement that assessed it, and a reader is listed those of the engagements they
    read."""


class FindingAssessment(Closed):
    """What has been judged about one finding: a revision of its engagement's VEX assessment."""

    status: VexStatus
    justification: str
    author: str
    revision: int


class FindingAssessmentRevision(FindingAssessment):
    created_at: str


class SecurityFindingRecord(_FeedShaped):
    """One vulnerability finding against a component of an active snapshot of the anchor, carrying the
    ``engagement`` of its snapshot.

    The fields below are this surface's, not the feed's. ``assessed_component_id`` is the component as an
    assessment of this finding names it; ``vex_assessment`` its current assessment, null where nothing has been
    recorded; ``vex_revisions``, at ``detail=full`` only, every revision in recorded order.
    """

    assessed_component_id: str | None = None
    vex_assessment: FindingAssessment | None = None
    vex_revisions: list[FindingAssessmentRevision] | None = None


class VexRevisionRecord(_FeedShaped):
    """One revision of a VEX assessment. Revisions are appended, never replaced."""


class SnapshotRecord(_FeedShaped):
    """One snapshot row, as the store holds it."""


class FieldRejection(Closed):
    field: str
    message: str


class SecurityComponentListResponse(PageEnvelope):
    """One page of an anchor's active components, by component id; ``reason`` where there is no store."""

    items: list[SecurityComponentRecord] = []
    #: True when the reader's ceiling is below the store's top level, so records above it may exist.
    visibility_limited: bool = False
    reason: str | None = None


class SecurityComponentResponse(Closed):
    """One component, addressed by the internal id this system minted for it.

    The row carries its external identifiers — ``purl``, ``bom_ref``, ``cpe``, and the source's own
    ``source_component_id`` — as data. They identify the *package*, in vocabularies other systems
    own; ``component_id`` identifies the resource here, and is the only one of them that is a path
    segment. A caller holding only a PURL resolves it through the collection filter first.
    """

    component: SecurityComponentRecord


class SecurityFindingListResponse(PageEnvelope):
    """One page of an anchor's active findings, by finding id; ``reason`` where there is no store."""

    items: list[SecurityFindingRecord] = []
    #: True when the reader's ceiling is below the store's top level, so records above it may exist.
    visibility_limited: bool = False
    reason: str | None = None


class SecurityMetricsResponse(Closed):
    """Aggregate posture for one anchor, or the reason there is none.

    ``availability`` is the field a client branches on: ``unavailable`` means the metrics could not
    be computed — no co-located store, or a snapshot that changed mid-evaluation — and every
    numeric field is then absent rather than zero. Zero and "not computed" are different postures
    and must not share a representation.
    """

    availability: Literal["available", "unavailable"]
    reason: str | None = None
    content_state: str | None = None
    visibility_limited: bool | None = None
    basis_snapshot_id: str | None = None
    basis_activated_at: str | None = None
    #: The engagement whose snapshot this posture is of: the one the request addressed. Another engagement's
    #: posture of the same element is read at that engagement's address.
    basis_engagement: str | None = None
    computed_classification: str | None = None
    component_count: int | None = None
    finding_total: int | None = None
    open_component_findings: dict[str, int] | None = None
    distinct_open_vulnerabilities: int | None = None
    severity_band_counts: dict[str, int] | None = None
    max_cvss_score: float | None = None
    max_severity_band: str | None = None
    applicability_unknown_count: int | None = None
    unknown_severity_finding_count: int | None = None
    suppressed_finding_count: int | None = None


class AssessedEntity(Closed):
    """One architecture entity carrying an active snapshot, with that snapshot's sizes. An entity assessed in
    several engagements the reader reads is listed once for each."""

    entity_id: str
    #: The engagement the snapshot was ingested in; null on one that records none.
    engagement: str | None
    snapshot_id: str
    bom_component_count: int
    finding_count: int


class SecuritySignalStatsResponse(Closed):
    """Snapshot-store aggregates, or the reason there are none."""

    reason: str | None = None
    total_snapshots: int | None = None
    active_snapshots: int | None = None
    assessed_entity_count: int | None = None
    assessed_entities: list[AssessedEntity] | None = None
    active_snapshot_bom_components: int | None = None
    active_snapshot_findings: int | None = None


class VexAssessmentListResponse(PageEnvelope):
    """One page of one pair's VEX revisions, oldest revision first."""

    items: list[VexRevisionRecord] = []
    visibility_limited: bool = False


class VexAssessmentResponse(Closed):
    """The revision a recorded assessment produced. Appended, so ``revision`` always advances."""

    assessment_id: str
    revision: int
    created_at: str


class SignalIngestResponse(Closed):
    """The outcome of an ingest, projected the same way the MCP tool projects it.

    ``status`` discriminates: ``activated`` carries the persisted counts alongside the submitted
    ones, so a caller seeing fewer findings than it sent can tell alias collapse from data loss;
    ``replayed`` names the snapshot the identical request already produced; ``invalid`` carries the
    field rejections.
    """

    status: str
    snapshot_id: str | None = None
    superseded_snapshot_id: str | None = None
    component_count: int | None = None
    finding_count: int | None = None
    submitted_component_count: int | None = None
    submitted_finding_count: int | None = None
    collapsed_finding_count: int | None = None
    stored_outcome: str | None = None
    reason: str | None = None
    message: str | None = None
    errors: list[FieldRejection] | None = None


class SecuritySnapshotDeletionResponse(Closed):
    """What the deletion removed, or why it removed nothing.

    Carries whichever of ``snapshot_id`` / ``anchor_entity_id`` addressed the deletion, so a log of
    the response says what was destroyed without needing the request beside it.
    """

    status: str
    snapshot_id: str | None = None
    anchor_entity_id: str | None = None
    message: str | None = None
    deleted: list[SnapshotRecord] = []
    deleted_count: int = 0


class AffectedComponent(Closed):
    """One component through which a vulnerability reaches an entity.

    ``suppressed`` is the VEX verdict applied, not a copy of ``vex_status``: a status of
    ``not_affected`` suppresses the finding, ``under_investigation`` does not, and a client counting
    open findings must not have to re-implement that mapping.
    """

    component_name: str
    component_purl: str
    component_version: str
    #: Whether the component is a direct dependency of the anchor or reached through another.
    directness: str
    severity_band: str | None
    cvss_score: float | None
    applicability: str
    vex_status: str | None
    suppressed: bool


class AffectedEntity(Closed):
    """One architecture entity a vulnerability reaches, with the components it reaches through.

    ``snapshot_activated_at`` is which snapshot said so: the answer is only as current as the scan
    behind it, and a reader deciding whether to act needs to know when that was.
    """

    anchor_entity_id: str
    #: The engagement whose active snapshot says so: an entity several engagements assess is listed once for
    #: each the reader reads, judged by that engagement's VEX assessments. Null on a snapshot that records none.
    engagement: str | None
    snapshot_activated_at: str
    #: Components whose finding is not suppressed by a current VEX assessment. Derived from
    #: ``components``, and carried because every caller needs it and the derivation is the VEX rule.
    open_component_count: int
    components: list[AffectedComponent]


class VulnerabilityImpactResponse(Closed):
    """Every visible entity affected by one vulnerability, by any of its aliases.

    ``found`` is false for an identifier no active snapshot mentions — which is not the same as one
    that affects nothing, and the two must not answer alike.
    """

    status: str | None = None
    found: bool | None = None
    affected: list[AffectedEntity] = []
    reason: str | None = None
    notes: list[str] | None = None
    canonical_id: str | None = None
    aliases: list[str] | None = None
    affected_entity_count: int | None = None
    open_entity_count: int | None = None
    max_severity_band: str | None = None
    max_cvss_score: float | None = None
    #: True when the reader's ceiling is below the store's top level: the difference between "affects
    #: nothing else" and "may affect things you cannot read". Never how many.
    visibility_limited: bool | None = None


class SignalAnchorTypeListResponse(Closed):
    """The admissible anchor types, so a client never redeclares the vocabulary."""

    anchor_types: list[str]


# The node record itself lives in ``assurance_nodes`` — with the two reads that serve it, and out of
# this module, which is over the file-length limit and may not grow.
class WorkingSetNodeItem(Closed):
    """One node of an analysis's working set, and how the analysis relates to it.

    ``relationship`` is stated per item rather than left to the caller to derive by intersecting two
    lists: a borrowed node has to look borrowed, and a reader of a combined analysis who loses that
    distinction reads another method's findings as this one's.
    """

    node: AssuranceNodeRecord
    relationship: Literal["authored", "referenced"]


class AnalysisNodePageResponse(Closed):
    """One page of the working set, with the role totals of the visible population.

    The totals describe the analysis, not the page — a caller showing "12 authored, 3 borrowed"
    would otherwise watch the numbers change as it scrolled. ``next_cursor`` is null on the last
    page; it is opaque, and the only thing to do with it is hand it back.

    ``next_cursor`` carries no default deliberately: the house pagination convention is
    ``{"items": [...], "next_cursor": null}``, so the key is *always* present and a default would
    publish it as possibly-absent — which is a different contract, and the one the client's
    ``Schema.NullOr`` would then reject on the last page.
    """

    items: list[WorkingSetNodeItem]
    next_cursor: str | None
    #: The size of the collection the page was cut from — the role asked for, or the whole working set.
    total: int
    authored_total: int
    referenced_total: int
    visibility_limited: bool = False


class FailureModeRollUpResponse(Closed):
    """One architecture element's FMEA row, rolled up to what a badge needs.

    ``unanswered_cells`` is as load-bearing as the priority: a worst-of over a partly-assessed row
    understates the risk, and a surface showing only the priority would present an incomplete
    assessment as a low one.
    """

    worst_action_priority: str | None
    high_count: int
    unanswered_cells: int
    #: The analyses that nominated this element as a candidate.
    nominated_by: list[str]


class ArchLensResponse(Closed):
    """The assurance findings that concern one architecture artifact.

    ``locked`` rather than a 423: this read is embedded in an entity view that must render whether
    or not the confidential store is open, and a locked store is a legitimate empty answer here —
    the caller needs to tell "locked" from "nothing found", which a refusal cannot express.
    """

    arch_artifact_id: str
    locked: bool
    nodes: list[AssuranceNodeRecord] = []
    count: int = 0
    visibility_limited: bool | None = None
    failure_mode_summary: FailureModeRollUpResponse | None = None


class GsnSourceBinding(Closed):
    """One assurance node bound to one node of a published GSN diagram."""

    assurance_node_id: str
    gsn_node_id: str


class GsnPublication(Closed):
    """One GSN diagram this analysis has been published to.

    ``binding_count`` is the number of bindings *in this list*, not the number recorded: the read
    filters by exposure before grouping, so a reader who may see two of five bound nodes is told two.
    Reporting five would disclose the existence of three nodes they cannot see, and the count is the
    obvious place for that to leak.
    """

    diagram_id: str
    binding_count: int
    source_bindings: list[GsnSourceBinding]


class GsnPublicationListResponse(PageEnvelope):
    """Every GSN publication of one analysis.

    Derived from the ``gsn-source`` arch-refs that recording leaves behind rather than from a
    publications table — there is one fact, so recording and reading back cannot disagree. A diagram
    with no bindings the reader may see is absent rather than listed with a count of zero.
    """

    #: One page of the publications, by diagram id.
    items: list[GsnPublication]
    visibility_limited: bool = False


class AssuranceNodeCreatedResponse(Closed):
    """The node a create produced, identified and named.

    Not the node record: a create answers with what it made, and a caller that wants the whole record
    reads it at the node's own address. Echoing the full record here would make every create pay for a
    read nobody asked for, and would put the node vocabulary in two places.

    ``verification_findings`` is present only when the write produced findings — an empty list and an
    absent key are the same news, and the absent one does not invite a caller to render "0 findings".
    """

    node_id: str
    node_type: str
    name: str
    verification_findings: list[AssuranceVerificationFinding] | None = None


class AssuranceNodeUpdatedResponse(Closed):
    """Which fields an edit actually changed.

    ``updated`` is the fields the store wrote, not the fields the request offered: an edit that sends
    a value identical to the stored one changes nothing, and a caller invalidating caches or writing
    an audit line needs to know which it was.
    """

    node_id: str
    updated: list[str]
    verification_findings: list[AssuranceVerificationFinding] | None = None
