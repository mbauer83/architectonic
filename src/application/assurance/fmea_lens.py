"""The failure-mode roll-up an architecture entity page shows.

A component page has to answer "is there anything here for me" in one glance, without anyone
navigating to the assurance area to find out. That is three facts: the worst priority band among
this element's failure modes, how many rows are at it, and how many cells nobody has examined.

Returns nothing at all when the element is not a candidate, so a page shows no widget rather than
an empty one — an empty panel reads as "analysed, nothing found", which is the opposite of what an
absent candidate means.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.application.assurance.element_identity import as_elements
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_rows import matrix_rows
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.assurance.fmea_action_priority import HIGH
from src.domain.assurance.fmea_factors import FactorAssessment

FAILURE_MODE = "failure-mode"


@dataclass(frozen=True)
class FailureModeRollUp:
    worst_action_priority: str | None
    high_count: int
    unanswered_cells: int
    nominated_by: tuple[str, ...]


def _row_for(
    arch_artifact_id: str,
    *,
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    nodes: Sequence[Mapping[str, object]],
    basis: ArchitectureBasis = ArchitectureBasis(),
) -> dict[str, object] | None:
    """The element's row across every analysis, or None when it is not a candidate.

    Deliberately not scoped to one analysis: an entity page asks whether anything about this element
    needs attention, wherever it was analysed. That is safe now that a cell lists every failure mode
    placed on it — when a cell held one, a failure mode of one analysis displaced another's here and
    the roll-up under-counted. A single failure mode's factors are not read from this row any more
    (`fmea_failure_mode_read`), because a row is the wrong place to look for one failure mode.

    Scoped to the element, because a page asking about one component must not pay to derive every
    element's factors, nor to read every judgement in the store. Exposure-filtered here, so a
    withheld failure mode cannot move a band or a count the page shows.
    """
    nodes, _withheld = policy.filter_nodes([dict(node) for node in nodes])
    arch_refs = as_elements(store.list_arch_refs(), basis.identity)
    # The GUI navigates by the full slugged id; the store keys on the stable one. Compared raw,
    # an element's own entity page reports no failure modes while the matrix shows several. A
    # promoted element's proxy id and its original id are one element (`element_identity`).
    element_key = basis.identity.key(arch_artifact_id)
    bound_here = {
        str(ref["assurance_node_id"]) for ref in arch_refs if str(ref.get("arch_artifact_id") or "") == element_key
    }
    visible_ids = frozenset(str(n["node_id"]) for n in nodes)
    edges = policy.filter_edges(list(store.list_edges()), visible_ids)
    failure_mode_ids = [
        str(n["node_id"]) for n in nodes
        if str(n.get("node_type", "")) == FAILURE_MODE and str(n["node_id"]) in bound_here
    ]
    stored = store.read_fmea_assessments(failure_mode_ids)
    rows = matrix_rows(
        nodes=list(nodes),
        edges=edges,
        arch_refs=arch_refs,
        assessments={
            node_id: [FactorAssessment.from_row(row) for row in revisions]
            for node_id, revisions in stored.items()
        },
        basis=basis,
        only_elements=frozenset({element_key}),
    )
    return next((r for r in rows if r["element_id"] == element_key), None)


def failure_mode_summary(
    arch_artifact_id: str,
    *,
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    nodes: Sequence[Mapping[str, object]],
    basis: ArchitectureBasis = ArchitectureBasis(),
) -> dict[str, object] | None:
    """This element's row, rolled up, or None when it is not a candidate."""
    row = _row_for(arch_artifact_id, store=store, policy=policy, nodes=nodes, basis=basis)
    if row is None:
        return None
    cells = row["cells"]
    assert isinstance(cells, list)
    rolled = FailureModeRollUp(
        worst_action_priority=row["worst_action_priority"],  # type: ignore[arg-type]
        high_count=sum(1 for c in cells if c["action_priority"] == HIGH),
        unanswered_cells=int(str(row["unanswered_cells"])),
        nominated_by=tuple(row["nominated_by"]),  # type: ignore[arg-type]
    )
    return {
        "worst_action_priority": rolled.worst_action_priority,
        "high_count": rolled.high_count,
        "unanswered_cells": rolled.unanswered_cells,
        "nominated_by": list(rolled.nominated_by),
    }
