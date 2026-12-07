"""Response contracts for the FMEA projection of an analysis: the matrix, and a recorded judgement.

Derived from ``fmea_rows.matrix_grid`` and ``fmea_cells.cell_payload``/``failure_mode_payload``, which
are what the handler serialises. Note what they do *not* emit: ``Cell.element_id`` and
``FailureModeCell.basis_digests`` are on the dataclasses and absent from the wire — the element is the
row's, and each factor carries its own digest. A DTO written from the dataclass rather than from the payload
would have published two fields nothing sends.

Two vocabularies are the domain's own at type level, ``assessment_state`` and the action-priority
band. The band matters most: ``indeterminate`` is a member of it, not an absence, and the one
confusion this grid must never permit is an unrated cell reading as a low-priority one.
"""

from __future__ import annotations

from src.application.assurance.fmea_failure_mode_read import Placement as FailureModePlacement
from src.domain.assurance.failure_modes import AssessmentState
from src.domain.assurance.fmea_action_priority import ActionPriority
from src.infrastructure.rest.contracts.wire_shape import Closed


class FmeaFactorAssessment(Closed):
    """One recorded judgement about a factor: what was decided, by whom, and why.

    The same shape whether the judgement still applies or has been superseded by a basis that
    moved. A reader has to be able to see that someone judged this, what they judged and on what
    grounds — before deciding whether a new basis changes the answer, and equally before defending
    a band that a judgement is currently setting.
    """

    value: str
    author: str
    justification: str
    #: Occurrence only: the kinds of fact the judgement rests on, as its author ticked them.
    cited_facts: list[str] | None = None
    #: Occurrence only: recorded against the whole list of facts before its author could tick any, and read
    #: as resting on none until someone judges again.
    awaits_review: bool | None = None
    #: Stated, true, where the author may be shown less than the store holds: the judgement is held to the whole
    #: store's picture, and was made from part of it.
    limited_view: bool | None = None


class FmeaFactorView(Closed):
    """One factor's effective value, and where it came from.

    ``value`` is null when the factor has no value a reader should act on — occurrence is
    asserted-only, so it has no derived value to fall back to. ``basis_digest`` is the digest of the
    model inputs the derived value came from, published because a judgement applies only while its
    basis still holds and a caller recording one has to send the digest back. Empty for occurrence, which
    is derived from nothing: a judgement about it names the evidence rows it rests on instead.
    """

    value: str | None
    basis: str
    basis_digest: str
    #: The judgement this value is, when a person made one that still applies. Null when the value
    #: is derived: nobody asserted it, so there is no rationale to answer with.
    assessment: FmeaFactorAssessment | None
    superseded: FmeaFactorAssessment | None


class FmeaCellDismissal(Closed):
    """Who judged this cell not credible, and why.

    Both fields empty on a cell that was not dismissed. Dismissing is a judgement someone is
    accountable for — it has to be as cheap as filling the cell in, or analysts write filler to make
    the grid look finished — so it is recorded with an author and a reason and it counts as coverage.
    """

    by: str = ""
    reason: str = ""


class FmeaFailureModeView(Closed):
    """One failure mode in its cell: its own state, factors and next action.

    ``factors`` is keyed by factor name. An open map with a closed value, deliberately: the factor set
    belongs to the FMEA vocabulary rather than to this contract. ``occurrence_is_requested`` is false
    where occurrence cannot change the band, and the field is then not rendered at all.

    ``evidence_key`` names this failure mode's entry in the answer's ``evidence`` table — what the
    model already knows about its element under its concern class. Null for a dismissed failure mode,
    which asks for no occurrence.
    """

    node_id: str
    state: AssessmentState
    action_priority: ActionPriority
    occurrence_is_requested: bool
    #: A key of the answer's ``next_actions``; empty when nothing would advance it.
    next_action_key: str
    dismissal: FmeaCellDismissal
    evidence_key: str | None
    factors: dict[str, FmeaFactorView]


class FmeaCellView(Closed):
    """One (element, guideword) cell, and every failure mode written against it.

    ``failure_modes`` is empty for a cell nobody has examined — the absence *is* the untouched state,
    and writing a node to say nothing has happened would make coverage depend on bookkeeping. It holds
    more than one where more than one thing can go wrong at the same pair; holding one, the cell kept
    whichever was placed last and the others vanished from the grid.

    ``state``, ``action_priority``, ``occurrence_is_requested`` and ``next_action_key`` are the cell's
    own standing over its failure modes: recorded if any is, the most urgent band among them.
    """

    guideword: str
    state: AssessmentState
    action_priority: ActionPriority
    occurrence_is_requested: bool
    next_action_key: str
    failure_modes: list[FmeaFailureModeView]


class FmeaEvidenceRow(Closed):
    """One kind of fact about an element, as an occurrence judgement cites it."""

    kind: str
    statement: str
    count: int
    digest: str


class FmeaOccurrenceEvidence(Closed):
    """One page of what the model already knows about one element under one concern class.

    ``rows`` is what an author ticks: one row per kind of fact, a sentence with a count and the digest a
    judgement citing it records, every row on every page. ``fact_lines`` is the instances behind the rows,
    one per line. Nothing in either proposes a rank or a rationale: the justification is the author's own.

    The evidence grows with the element's neighbourhood, so every read states it a page of facts at a
    time: ``total`` counts every fact, and ``next_cursor``, null on the last page, is passed back as
    ``cursor`` to the failure mode's factor read (``GET /api/assurance/nodes/{id}/factors``) for the
    next. A matrix page states the first page of each entry.
    """

    element_id: str
    concern_class: str
    fact_lines: str
    rows: list[FmeaEvidenceRow]
    total: int
    next_cursor: str | None


class FmeaMatrixRow(Closed):
    """One candidate element, crossed with every guideword.

    ``element_name`` and ``element_type`` are empty when the architecture model cannot describe the
    element. The row still exists, keyed by its id — which is honest, where inventing a label for
    something nothing can describe would not be.

    ``answered_cells`` and ``unanswered_cells`` are both stated rather than one and a total: a
    dismissal counts as answered, so the split is the coverage figure and deriving it from a length
    would get it wrong. ``worst_action_priority`` is null when no cell has a failure mode at all.
    """

    element_id: str
    element_name: str
    element_type: str
    nominated_by: list[str]
    cells: list[FmeaCellView]
    answered_cells: int
    unanswered_cells: int
    worst_action_priority: ActionPriority | None


class FmeaMatrixResponse(Closed):
    """One page of the failure-mode matrix of one analysis.

    Scoped to an analysis by construction: unscoped, this returned every failure mode in the store
    under a heading that said "all", and with two analyses it read as a single ranking. An analysis of
    another method has no matrix and answers a typed 409 rather than an empty grid that reads clean.

    Paged by row in element-id order: ``total`` counts every row of the analysis, and ``next_cursor``,
    null on the last page, is passed back as ``cursor`` for the next. ``evidence`` holds each piece of
    evidence the page's failure modes cite, once, keyed by their ``evidence_key``: it depends only on
    the element and the concern class, and a copy on every cell made the whole grid larger than the
    transport could carry. ``next_actions`` likewise states the sentence behind each
    ``next_action_key`` the page names, once.

    ``occurrence_scale`` travels with the matrix because a recording surface has to offer the members
    of the scale and nothing else, and restating an ordinal set whose order is load-bearing in the
    client would be a second source of truth for it.
    """

    analysis_id: str
    rows: list[FmeaMatrixRow]
    total: int
    next_cursor: str | None
    next_actions: dict[str, str]
    evidence: dict[str, FmeaOccurrenceEvidence]
    occurrence_scale: list[str]


class FmeaKeyedOccurrenceEvidence(FmeaOccurrenceEvidence):
    """Occurrence evidence stated inline, with the key a matrix answer would cite it by."""

    key: str


class FmeaFailureModeFactorsResponse(Closed):
    """One failure mode's factors, read directly rather than found in a grid.

    Answers for every visible failure mode, including one no matrix shows, and ``placement`` says why
    a grid shows it or not: ``in-grid`` (``shares_cell_with`` names the other failure modes of its
    analysis in the same cell), ``unbound``, ``no-guideword`` or ``not-nominated``. ``element_id`` is
    null for an unbound failure mode, and ``occurrence_evidence`` is null where there is no element to
    know anything about, or the failure mode was dismissed.
    """

    failure_mode_id: str
    analysis_id: str
    element_id: str | None
    guideword: str
    placement: FailureModePlacement
    shares_cell_with: list[str]
    state: AssessmentState
    action_priority: ActionPriority
    occurrence_is_requested: bool
    next_action: str
    dismissal: FmeaCellDismissal
    factors: dict[str, FmeaFactorView]
    occurrence_evidence: FmeaKeyedOccurrenceEvidence | None


class FmeaFactorRecordedResponse(Closed):
    """The revision a recorded judgement produced.

    ``revision`` always advances: this appends to a series rather than replacing a value, which is why
    the route is a POST. Sending the same judgement twice produces two revisions, and keeping the
    series is the point — a factor's history is the evidence that it was considered.
    """

    node_id: str
    factor: str
    value: str
    revision: int
    created_at: str
