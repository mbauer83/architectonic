"""One cell of the failure-mode matrix: which of three states it is in, and what it says.

Split from the matrix assembly because the two answer different questions. Assembly decides *which*
(element, guideword) pairs a reader is offered; this decides what one of them reports once offered —
its factors, whether occurrence could still change the band, and what to do next about it.

**Every cell reports which of three states it is in**, because two states would leave an empty cell
meaning either "nobody looked" or "someone looked and found nothing" — and an unstarted analysis
would then be indistinguishable from a complete one.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from src.application.assurance.fmea_derivation import derive_factors
from src.application.assurance.fmea_evidence_table import EvidenceTable, KeyedEvidence
from src.application.assurance.node_attributes import attribute
from src.domain.assurance.failure_modes import NOT_CREDIBLE, RECORDED, UNTOUCHED
from src.domain.assurance.fmea_action_priority import (
    INDETERMINATE,
    action_priority,
    occurrence_is_decisive,
    urgency_rank,
    worst_band,
)
from src.domain.assurance.fmea_factors import (
    DETECTABILITY,
    FMEA_FACTORS,
    OCCURRENCE,
    SEVERITY,
    EffectiveFactor,
    FactorAssessment,
    effective_factor,
)

#: A cell nobody dismissed, stated rather than omitted.
#:
#: This was ``{}``, and the served body then carried ``"dismissal": {}`` for every undismissed cell
#: while the published contract declares both fields present with an empty default. The handler
#: validates its payload against the response model but ships the payload, not the model's dump, so
#: a defaulted field that the payload omits is absent on the wire and present in the document. The
#: generated client type reads it as always sent, so decoding threw and the whole matrix page
#: rendered blank — for exactly the analyses where nothing had been dismissed yet, which is every
#: new one.
NO_DISMISSAL: Mapping[str, str] = {"by": "", "reason": ""}


@dataclass(frozen=True)
class WholeGraph:
    """The whole assurance graph, for the digests a judgement is held to, where the reader's view is part of it.

    A digest names the picture a judgement was made against, and every reader must compute the same one: a
    judgement recorded against a reader's partial view would be retired the moment a reader who sees more
    looked, and the verifier reads the whole store. So values are derived over what the reader sees and
    digests over everything; the digest is a hash, which says nothing of what was withheld.
    """

    nodes: Sequence[Mapping[str, object]]
    edges: Sequence[Mapping[str, object]]


@dataclass(frozen=True)
class FailureModeCell:
    """One failure mode in its cell: its own state, factors and next action.

    Separate from the cell because a cell is an (element, guideword) pair and more than one failure
    mode can be written against one pair. Holding a single failure mode, the cell kept whichever was
    placed last and dropped the rest from the grid — and from every read that found a failure mode's
    factors by finding its cell.
    """

    node_id: str
    state: str
    factors: Mapping[str, EffectiveFactor] = field(default_factory=dict)
    basis_digests: Mapping[str, str] = field(default_factory=dict)
    """Per factor, the digest of the model inputs its derived value came from. Published because a
    judgement applies only while its basis still holds, so a caller recording one has to send the
    digest back — and without it here there is nowhere to read it from. An assessment filed against
    a digest that never matched is retained but never applies, which for occurrence (asserted-only,
    with no derived value to fall back to) means the row stays undecidable however carefully it was
    judged."""
    evidence: KeyedEvidence | None = None
    """What the model already knows about the element, by reference into the answer's evidence
    table. None for a dismissed failure mode, which asks for no occurrence, and for one bound to no
    element, about which the model knows nothing."""
    action_priority: str = INDETERMINATE
    occurrence_is_requested: bool = False
    """False where occurrence cannot change the band, so the field is not rendered at all."""
    next_action_key: str = ""
    """A key of `NEXT_ACTIONS`, or "" when nothing would advance it."""
    dismissal: Mapping[str, str] = field(default_factory=lambda: dict(NO_DISMISSAL))

    @property
    def next_action(self) -> str:
        return NEXT_ACTIONS.get(self.next_action_key, "")


@dataclass(frozen=True)
class Cell:
    """One (element, guideword) pair, and every failure mode written against it."""

    element_id: str
    guideword: str
    failure_modes: tuple[FailureModeCell, ...] = ()

    @property
    def state(self) -> str:
        """Untouched with none; recorded when any failure mode is; not credible when all are dismissed."""
        if not self.failure_modes:
            return UNTOUCHED
        return RECORDED if any(fm.state == RECORDED for fm in self.failure_modes) else NOT_CREDIBLE

    @property
    def action_priority(self) -> str:
        """The most urgent band among its recorded failure modes, by the same rule a row rolls up by."""
        return worst_band([fm.action_priority for fm in self.failure_modes if fm.state == RECORDED]) or INDETERMINATE

    @property
    def occurrence_is_requested(self) -> bool:
        return any(fm.occurrence_is_requested for fm in self.failure_modes)

    @property
    def next_action_key(self) -> str:
        """`examine` when untouched; otherwise the next action of its most urgent failure mode that has
        one, by the band the cell itself reports, the first by id between two equally urgent."""
        if not self.failure_modes:
            return next_action_key(UNTOUCHED, {}, INDETERMINATE)
        advancing = [fm for fm in self.failure_modes if fm.next_action_key]
        return min(advancing, key=_urgency).next_action_key if advancing else ""


def _urgency(fm: FailureModeCell) -> tuple[int, str]:
    """A recorded failure mode by its band; a dismissed one after every band; then by id."""
    return (urgency_rank(fm.action_priority) if fm.state == RECORDED else urgency_rank(""), fm.node_id)


#: The things that advance a cell, by key. A key, because the grid states the same few sentences on
#: hundreds of cells: a rendering that must stay small names the key and states the table once.
NEXT_ACTIONS: Mapping[str, str] = {
    "examine": "Examine this guideword: record a failure mode, or dismiss it as not credible.",
    "link-effect": "Link an effect to a hazard, so severity can be derived.",
    "add-detection": "Nothing detects this failure — add a detection control, or accept the worst band.",
    "record-occurrence": "Record an occurrence with a rationale; the band cannot be decided without it.",
}


def next_action_key(cell_state: str, factors: Mapping[str, EffectiveFactor], priority: str) -> str:
    """The one thing that would advance this row, as a key of `NEXT_ACTIONS`; "" when nothing would.

    Generated from the same conditions the verifier reports, so a reader never has to map a finding
    code back to a row. One source, two renderings.
    """
    if cell_state == UNTOUCHED:
        return "examine"
    if cell_state == NOT_CREDIBLE:
        return ""
    if factors.get(SEVERITY) is not None and factors[SEVERITY].value is None:
        return "link-effect"
    if factors.get(DETECTABILITY) is not None and factors[DETECTABILITY].value == "very-low":
        return "add-detection"
    if priority == INDETERMINATE and factors.get(OCCURRENCE) is not None and factors[OCCURRENCE].value is None:
        return "record-occurrence"
    return ""


def concern_class_of(node: Mapping[str, object]) -> str:
    """The failure mode's concern class, which decides whether security signals are evidence."""
    return str(attribute(node, "concern_class") or node.get("concern_class") or "")


def failure_mode_cell(
    element_id: str | None,
    node: Mapping[str, object],
    *,
    nodes: Sequence[Mapping[str, object]],
    edges: Sequence[Mapping[str, object]],
    assessments: Mapping[str, Sequence[FactorAssessment]],
    evidence: EvidenceTable,
    whole: WholeGraph | None = None,
) -> FailureModeCell:
    """What one failure mode reports: the one derivation both the grid and the per-failure-mode read use.

    `element_id` is None for a failure mode bound to no element. Its occurrence evidence is then none —
    the model says nothing about an element that is not named — rather than a fact invented for it.

    `whole` is the whole store where the reader sees part of it: the values are derived over `nodes` and
    `edges`, the digests over `whole` (`WholeGraph`).
    """
    node_id = str(node["node_id"])
    state = str(attribute(node, "assessment_state") or RECORDED)
    if state == NOT_CREDIBLE:
        return FailureModeCell(
            node_id=node_id,
            state=NOT_CREDIBLE,
            dismissal={
                "by": str(attribute(node, "dismissed_by") or ""),
                "reason": str(attribute(node, "dismissal_rationale") or ""),
            },
        )
    cited = None if element_id is None else evidence.evidence_for(element_id, concern_class_of(node))
    derived = derive_factors(node_id, nodes=nodes, edges=edges)
    digests = (
        derived.digests if whole is None
        else derive_factors(node_id, nodes=whole.nodes, edges=whole.edges).digests
    )
    rows = list(assessments.get(node_id, ()))
    derived_values = {
        SEVERITY: derived.severity.value,
        DETECTABILITY: derived.detectability.value,
        OCCURRENCE: None,
    }
    factors = {
        factor: effective_factor(
            factor,
            assessments=[a for a in rows if a.factor == factor],
            derived_value=derived_values[factor],
            current_basis_digest=digests.get(factor, ""),
            row_digests=(
                None if not evidence.basis.assembled else cited.evidence.row_digests() if cited else {}
            ),
        )
        for factor in FMEA_FACTORS
    }
    priority = action_priority(
        factors[SEVERITY].value, factors[OCCURRENCE].value, factors[DETECTABILITY].value,
    )
    # Asked for only where it could change the band. Both inputs are derived, so the answer is
    # known before anyone is asked; where either is absent the question cannot be settled yet, so
    # the field is offered rather than suppressed.
    severity_value = factors[SEVERITY].value
    detectability_value = factors[DETECTABILITY].value
    requested = (
        severity_value is None
        or detectability_value is None
        or occurrence_is_decisive(severity_value, detectability_value)
    )
    return FailureModeCell(
        node_id=node_id,
        state=RECORDED,
        factors=factors,
        basis_digests=dict(digests),
        evidence=cited,
        action_priority=priority,
        occurrence_is_requested=requested,
        next_action_key=next_action_key(RECORDED, factors, priority),
    )


def cell_for(
    element_id: str,
    guideword: str,
    placed: Sequence[Mapping[str, object]],
    *,
    nodes: Sequence[Mapping[str, object]],
    edges: Sequence[Mapping[str, object]],
    assessments: Mapping[str, Sequence[FactorAssessment]],
    evidence: EvidenceTable,
    whole: WholeGraph | None = None,
) -> Cell:
    """The cell at (element, guideword), holding every failure mode placed there, in id order."""
    return Cell(
        element_id=element_id,
        guideword=guideword,
        failure_modes=tuple(
            failure_mode_cell(
                element_id, node, nodes=nodes, edges=edges, assessments=assessments, evidence=evidence, whole=whole,
            )
            for node in sorted(placed, key=lambda n: str(n["node_id"]))
        ),
    )


def cell_payload(cell: Cell) -> dict[str, object]:
    """A cell as the full grid states it: its own standing, and each failure mode in it.

    Next actions are named by key ("" for none): the grid states the same few sentences on hundreds of
    cells, so an answer carries them once, in `NEXT_ACTIONS` order, beside the rows.
    """
    return {
        "guideword": cell.guideword,
        "state": cell.state,
        "action_priority": cell.action_priority,
        "occurrence_is_requested": cell.occurrence_is_requested,
        "next_action_key": cell.next_action_key,
        "failure_modes": [failure_mode_payload(fm) for fm in cell.failure_modes],
    }


def failure_mode_payload(fm: FailureModeCell) -> dict[str, object]:
    """One failure mode's standing. Its evidence is named by key, and stated once in the answer's table."""
    return {
        "node_id": fm.node_id,
        "state": fm.state,
        "action_priority": fm.action_priority,
        "occurrence_is_requested": fm.occurrence_is_requested,
        "next_action_key": fm.next_action_key,
        "dismissal": dict(fm.dismissal),
        "evidence_key": fm.evidence.key if fm.evidence else None,
        "factors": {
            name: {
                "value": factor.value,
                "basis": factor.basis,
                "basis_digest": fm.basis_digests.get(name, ""),
                "assessment": _assessment_payload(factor.assessment),
                "superseded": _assessment_payload(factor.superseded_assessment),
            }
            for name, factor in fm.factors.items()
        },
    }


def _assessment_payload(assessment: FactorAssessment | None) -> dict[str, object] | None:
    """One recorded judgement, in the one shape both the applying and the superseded one use.

    The applying one used to be absent, so a rationale the write path *refuses a value without*
    could not be read back through any surface: the value and its basis were published, and who
    decided it and why were reachable only by opening the encrypted store. The two are the same
    kind of fact, so they are the same shape rather than two.
    """
    return None if assessment is None else {
        "value": assessment.value,
        "author": assessment.author,
        "justification": assessment.justification,
        **({"limited_view": True} if assessment.limited_view else {}),
        **({} if assessment.factor != OCCURRENCE else {
            "cited_facts": list(assessment.cited_facts or ()),
            "awaits_review": assessment.awaits_review,
        }),
    }
