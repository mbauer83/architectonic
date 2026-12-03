"""One failure mode's factors, read directly rather than found in a grid.

Recording a factor needs the digest of the basis the judgement is made against, so every failure mode
has to be able to say what its factors are and what they derive from. That report used to be found by
building the failure mode's matrix row and picking its cell, and so it was null whenever the failure
mode was in no cell — which had four causes, none of them "this failure mode has no factors":

* it is bound to no element, so it has no row;
* its element is named by no control structure, so the element is not a candidate;
* its `failure_type` is no guideword, so no column holds it;
* another failure mode on the same (element, guideword) — of this analysis or of another one — took
  the cell, because a cell held one failure mode and the last one placed won.

Here the failure mode is derived on its own through `fmea_cells.failure_mode_cell`, the same
derivation the grid uses, so the two cannot disagree; and where it is absent from a grid the answer
says why in `placement` instead of being absent itself.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from src.application.assurance.element_identity import as_elements
from src.application.assurance.exposure import AssuranceExposurePolicy, Visible
from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_cells import FailureModeCell, failure_mode_cell, failure_mode_payload
from src.application.assurance.fmea_evidence_table import EvidenceTable
from src.application.assurance.fmea_rows import BINDS_TO, FAILURE_MODE, candidates, placed_failure_modes
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.artifact_id import canonical_entity_key
from src.domain.assurance.failure_modes import FAILURE_GUIDEWORD_SLUGS
from src.domain.assurance.fmea_factors import FactorAssessment

#: Where a failure mode stands relative to its analysis's matrix, and so why a grid shows it or not.
#:
#: * `in-grid` — in the cell at its element and guideword (beside `shares_cell_with`, if any);
#: * `unbound` — bound to no element, so there is no row to place it in;
#: * `no-guideword` — its `failure_type` is not one of the guidewords, so no column holds it;
#: * `not-nominated` — its element is named by no control structure, so the element has no row.
#:
#: Where several hold, the first in this order is stated: each later one is only a question once the
#: earlier ones are settled.
Placement = Literal["in-grid", "unbound", "no-guideword", "not-nominated"]


@dataclass(frozen=True)
class FailureModeFactors:
    """One failure mode's factors, where it stands in its matrix, and what the model knows about it."""

    failure_mode_id: str
    analysis_id: str
    element_id: str | None
    guideword: str
    placement: Placement
    shares_cell_with: tuple[str, ...]
    """The other failure modes of the same analysis in the same cell, in id order."""
    cell: FailureModeCell

    def payload(self) -> dict[str, object]:
        """The whole report: every fact of the evidence, as the recording form quotes it."""
        cited = self.cell.evidence
        return self._reported(None if cited is None else {"key": cited.key, **cited.payload()})

    def summary(self) -> dict[str, object]:
        """The report with its evidence as a matrix page states it: the first facts of each kind.

        The evidence is the one part that grows with the element's neighbourhood — a hub's runs to
        hundreds of lines — so this is the form a surface with a small answer budget sends. The
        factors and their digests are whole in both: a digest is of every fact, stated or not.
        """
        cited = self.cell.evidence
        return self._reported(None if cited is None else {"key": cited.key, **cited.summary()})

    def _reported(self, evidence: dict[str, object] | None) -> dict[str, object]:
        reported = failure_mode_payload(self.cell)
        return {
            "failure_mode_id": self.failure_mode_id,
            "analysis_id": self.analysis_id,
            "element_id": self.element_id,
            "guideword": self.guideword,
            "placement": self.placement,
            "shares_cell_with": list(self.shares_cell_with),
            **{name: reported[name] for name in _REPORTED},
            # The sentence, not its key: one failure mode has one next action, so there is no
            # table to state it in once.
            "next_action": self.cell.next_action,
            # Inline rather than by key: this answer is one failure mode, so there is one piece of
            # evidence and nothing to state twice.
            "occurrence_evidence": evidence,
        }


#: What the per-failure-mode answer carries of the grid's own rendering of a failure mode.
_REPORTED: tuple[str, ...] = (
    "state", "action_priority", "occurrence_is_requested", "dismissal", "factors",
)


@dataclass(frozen=True)
class NotAFailureMode:
    """No failure mode with this id is visible: absent, withheld, or another kind of node."""

    node_id: str


FailureModeFactorsOutcome = FailureModeFactors | NotAFailureMode


def failure_mode_factors(
    failure_mode_id: str,
    *,
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    read_basis: Callable[[], ArchitectureBasis],
) -> FailureModeFactorsOutcome:
    """Derive one failure mode's factors, never by way of a cell another failure mode could hold.

    Exposure-filtered like the matrix: the nodes and edges a derivation walks are the visible ones,
    so a withheld node cannot move a factor a caller can see. `read_basis` is called only once the id
    is known to name a visible failure mode.
    """
    outcome = policy.apply_node(store.get_node(failure_mode_id))
    if not isinstance(outcome, Visible) or str(outcome.value.get("node_type") or "") != FAILURE_MODE:
        return NotAFailureMode(failure_mode_id)
    node = outcome.value
    nodes, _withheld = policy.filter_nodes(store.list_nodes())
    visible_ids = frozenset(str(n["node_id"]) for n in nodes)
    basis = read_basis()
    arch_refs = as_elements(store.list_arch_refs(), basis.identity)
    element = _bound_element(failure_mode_id, arch_refs)
    guideword = str(node.get("failure_type") or "")
    analysis_id = str(node.get("analysis_id") or "")
    stored = store.read_fmea_assessments([failure_mode_id])
    cell = failure_mode_cell(
        element, node,
        nodes=nodes,
        edges=policy.filter_edges(store.list_edges(), visible_ids),
        assessments={
            node_id: [FactorAssessment.from_row(row) for row in revisions]
            for node_id, revisions in stored.items()
        },
        evidence=EvidenceTable(basis=basis),
    )
    return FailureModeFactors(
        failure_mode_id=failure_mode_id,
        analysis_id=analysis_id,
        element_id=element,
        guideword=guideword,
        placement=_placement(element, guideword, nodes=nodes, arch_refs=arch_refs),
        shares_cell_with=_cell_mates(
            failure_mode_id, element, guideword, analysis_id, nodes=nodes, arch_refs=arch_refs,
        ),
        cell=cell,
    )


def _bound_element(failure_mode_id: str, arch_refs: Sequence[Mapping[str, object]]) -> str | None:
    """The element this failure mode names, in the stable form the grid keys rows on."""
    bound = sorted(
        canonical_entity_key(str(ref["arch_artifact_id"]))
        for ref in arch_refs
        if str(ref.get("ref_type")) == BINDS_TO and str(ref.get("assurance_node_id")) == failure_mode_id
    )
    return bound[0] if bound else None


def _placement(
    element: str | None,
    guideword: str,
    *,
    nodes: Sequence[Mapping[str, object]],
    arch_refs: Sequence[Mapping[str, object]],
) -> Placement:
    if element is None:
        return "unbound"
    if guideword not in FAILURE_GUIDEWORD_SLUGS:
        return "no-guideword"
    nominated = {candidate.element_id for candidate in candidates(nodes=nodes, arch_refs=arch_refs)}
    return "in-grid" if element in nominated else "not-nominated"


def _cell_mates(
    failure_mode_id: str,
    element: str | None,
    guideword: str,
    analysis_id: str,
    *,
    nodes: Sequence[Mapping[str, object]],
    arch_refs: Sequence[Mapping[str, object]],
) -> tuple[str, ...]:
    """The other failure modes this analysis placed at the same (element, guideword)."""
    if element is None:
        return ()
    same_analysis = [
        n for n in nodes
        if str(n.get("node_type", "")) != FAILURE_MODE or str(n.get("analysis_id") or "") == analysis_id
    ]
    placed = placed_failure_modes(nodes=same_analysis, arch_refs=arch_refs).get(element, {}).get(guideword, [])
    return tuple(sorted(str(n["node_id"]) for n in placed if str(n["node_id"]) != failure_mode_id))
