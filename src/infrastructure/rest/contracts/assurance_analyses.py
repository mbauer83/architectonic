"""Response contracts for the assurance analysis aggregate: the collection, the detail read, the writes.

The analysis is the aggregate root for a unit of STPA/CAST/GRC/FMEA work, and every one of these
bodies is a projection of the one record the store now returns — canonical across all four backends
(``assurance/_analysis_records.ANALYSIS_RECORD_FIELDS``). That guarantee is what makes closing these
possible at all: before it, the record's key set depended on which store the deployment ran, so a
contract closed against one answered 500 on another.

``method`` and ``status`` are the domain's own vocabularies at type level, so a method the domain
retires cannot go on being published here. ``tlp`` is deliberately a plain string: nothing validates
it on the way in (``assurance_analysis.create_analysis`` checks name, method and status only, and the
exposure policy reads an unrecognised value as the most sensitive), so declaring a closed set would
document a guarantee the write path does not make.

Every read here is exposure-filtered before the counts are taken. A total counted before filtering
would disclose the existence of what the ceiling withholds, through a number nobody thinks of as
content; ``visibility_limited`` is how a reader learns their view is partial without learning by how
much.
"""

from __future__ import annotations

from src.domain.assurance.assurance_analysis import AnalysisMethod, AnalysisStatus
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class AssuranceAnalysisRecord(Closed):
    """One analysis, as every backend now hands it back.

    ``group_id`` is filing and is null until someone files it — present-and-null rather than absent,
    because "not filed" is an answer and a missing key is not. ``architecture_anchor_id`` is empty
    when the analysis spans several systems rather than naming one: the binding then lives on its
    individual nodes' architecture references.
    """

    analysis_id: str
    group_id: str | None
    name: str
    method: AnalysisMethod
    architecture_anchor_id: str
    status: AnalysisStatus
    tlp: str
    created_at: str
    updated_at: str
    #: The engagement the analysis was made in; null on one made before analyses recorded one.
    engagement: str | None


class AssuranceAnalysisListResponse(PageEnvelope):
    """One page of the analyses this reader may see, by id, and whether that is all of them.

    ``total`` counts the visible analyses, never the unfiltered population, which is why the withheld
    cardinality appears nowhere.
    """

    items: list[AssuranceAnalysisRecord]
    visibility_limited: bool


class AssuranceAnalysisSummary(Closed):
    """An analysis named just enough to show beside something it owns or uses.

    Mirrors ``assurance_provenance.analysis_summary`` field for field — the five it selects, and no
    more. The rest of the record is deliberately absent: this appears next to a *node*, where a reader
    needs to know whose work they are looking at, not when the analysis was last touched.
    """

    analysis_id: str
    name: str
    method: AnalysisMethod
    status: AnalysisStatus
    group_id: str | None


class AssuranceGroupRecord(Closed):
    """One filing group: a name, a description, and when it was made.

    No classification of its own, which is what distinguishes a group from the analyses it holds —
    the store's ceiling governs those. It belongs to the engagement it was made in, and is listed only
    to readers of that engagement.
    """

    group_id: str
    name: str
    description: str
    created_at: str
    updated_at: str
    #: The engagement the group was made in; null on one made before groups recorded one.
    engagement: str | None


class AssuranceGroupListResponse(PageEnvelope):
    """One page of the groups, in the order a reader expects to file into them (by name, then id)."""

    items: list[AssuranceGroupRecord]


class AssuranceParticipatingNodesResponse(PageEnvelope):
    """The nodes an analysis draws on without having authored them.

    Ids rather than records: a caller who wants the nodes themselves wants the working-set page
    (``GET /analyses/{id}/nodes``), which states each item's relationship. This answers the narrower
    question — which participations does this analysis hold — and answering it with whole nodes would
    duplicate that collection at a second address.

    ``total`` counts the filtered ids, so it agrees with what the reader can see rather than with what
    is stored.
    """

    analysis_id: str
    #: One page of the participating node ids, in id order.
    items: list[str]
    visibility_limited: bool


class AssuranceAnalysisDetailResponse(Closed):
    """One analysis with the size of its authored contents, as far as this reader may see.

    ``node_count`` counts the analysis's own nodes after exposure filtering, so it agrees with the
    node list the reader then opens rather than with the store.
    """

    analysis: AssuranceAnalysisRecord
    node_count: int


class AssuranceGuidanceResponse(Closed):
    """Method coaching for one topic: what it is, why it matters, how to do it, and what says so.

    Static content, so this route is callable with the store locked — there is nothing confidential in
    an explanation of what a hazard is, and a wizard that could not explain its own step until the
    store was unlocked would be useless exactly when a newcomer needs it.

    The three trailing fields are prose a particular topic adds and the others do not: an FMEA reader
    arriving from a spreadsheet tradition needs to be told what is deliberately absent
    (``if_you_already_know_fmea``), and the two priority notes exist because the commonest way to
    misuse an action-priority band is to treat it as permission to skip a constraint. Optional here
    because they are per-topic, not because they are unreliable.
    """

    topic: str
    step: str
    what: str
    why: str
    how: str
    standards: list[str]
    step_numbering: str | None = None
    """How this decomposition's step numbers map onto the source method's, on STPA topics only.

    Present because the numbers visibly disagree with the Handbook's four: without the mapping, a
    reader who knows the method reads "Step 6" as a miscount rather than as a finer split.
    """
    if_you_already_know_fmea: str | None = None
    priority_never_overrides_a_constraint: str | None = None
    targeting_signals_are_not_factors: str | None = None
