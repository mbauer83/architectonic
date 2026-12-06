"""The failure-mode matrix of one analysis, as every surface asks for it.

A matrix is a projection *of an analysis*. The REST route and the MCP tool both assembled it
themselves, and they disagreed about the part that matters: the route required an FMEA analysis and
refused anything else, while the tool took an optional id and, without one, placed every failure mode
in the store into one grid — the unscoped reading the analysis-aggregate decision removed. Two
assemblies of one projection is how that happened, so there is one here and both call it.

**Rows are scoped; the causal chain behind them is not.** Failure modes are narrowed to the ones the
analysis produced. Everything else is read in full, because a failure mode's hazards belong to the
analysis that produced *them*, and filtering the traversal would report every matrix as incomplete.

**Two renderings of one grid.** The full row is what a recording surface needs: every failure mode
in every cell with its factors, basis and digest. The drafted occurrence rationale is not on the
cells: it depends only on the element and the concern class, so it is stated once per pair in the
answer's evidence table and the cells name it by key. The summary row answers the question the grid
exists for — what has been examined, what is left, what is worst — and names the failure modes to
read for the rest.

**Paged by row.** The grid grows with the analysis, and a single answer of every row crossed the
transport's event limit at fifty rows. A page is cut by element id, so it is stable across writes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from src.application.assurance.element_identity import as_elements
from src.application.assurance.exposure import AssuranceExposurePolicy, Visible
from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_cells import NEXT_ACTIONS, WholeGraph
from src.application.assurance.fmea_rows import FAILURE_MODE, candidates, matrix_grid
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.domain.assurance.fmea_factors import FactorAssessment
from src.domain.paging import page_after

FMEA_METHOD = "FMEA"

#: What a summary cell keeps: where it stands and what would advance it. `node_ids` are the handles
#: to everything left out — `assurance_fmea_factors` on one returns its factors and the digests to
#: record against. The next action is named by key: the same four sentences recur on every row, so
#: the summary states them once in `next_actions`.
SUMMARY_CELL_FIELDS: tuple[str, ...] = (
    "guideword",
    "state",
    "node_ids",
    "action_priority",
    "occurrence_is_requested",
    "next_action_key",
)

#: What an untouched summary cell keeps. It has no failure mode, so no node, no band and no
#: occurrence question; stating `[]`, `indeterminate` and `false` on every unexamined cell would be
#: the same three constants on most of the grid.
UNTOUCHED_SUMMARY_FIELDS: tuple[str, ...] = ("guideword", "state", "next_action_key")


@dataclass(frozen=True)
class AnalysisMatrix:
    """One page of the rows of one FMEA analysis, in the full shape `matrix_grid` produces.

    `evidence` is the table the page's failure modes cite by key, holding only what this page cites.
    `total` counts every row the analysis has, not the page.
    """

    analysis_id: str
    rows: tuple[Mapping[str, object], ...]
    evidence: Mapping[str, Mapping[str, object]]
    next_cursor: str | None
    total: int

    @property
    def next_actions(self) -> dict[str, str]:
        """The sentence behind each next-action key the page's cells name, and no other."""
        return next_actions_cited(self.rows)


@dataclass(frozen=True)
class MatrixAnalysisNotFound:
    """No such analysis, or one above the session's ceiling — deliberately indistinguishable."""

    analysis_id: str


@dataclass(frozen=True)
class MatrixMethodMismatch:
    """The analysis exists and is readable, and its method defines no failure-mode matrix."""

    analysis_id: str
    actual_method: str


MatrixOutcome = AnalysisMatrix | MatrixAnalysisNotFound | MatrixMethodMismatch


@dataclass(frozen=True)
class MatrixPageRequest:
    """Which rows a caller wants: optionally one element's, and at most `limit` after `cursor`."""

    only_elements: frozenset[str] | None = None
    limit: int | None = None
    cursor: str | None = None


def matrix_of_analysis(
    analysis_id: str,
    *,
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    read_basis: Callable[[], ArchitectureBasis],
    page: MatrixPageRequest = MatrixPageRequest(),
) -> MatrixOutcome:
    """Assemble one page of the matrix of `analysis_id`, or say why there is none.

    Exposure-filtered before anything is assembled, so a withheld node cannot influence a count or a
    priority a caller can see. The caller has already established that the store is open.

    Paged by element before anything is derived: the candidates are cheap to list, and only the
    page's rows pay for factors and evidence. Rows are in element-id order, which is total, so the
    cursor neither skips nor repeats a row when the analysis changes between two pages.

    `read_basis` is called only once the analysis is known to have a matrix: the architecture graph
    is assembled per request and never cached, and a refusal should not pay for one.
    """
    outcome = policy.apply_analysis(store.get_analysis(analysis_id))
    if not isinstance(outcome, Visible):
        return MatrixAnalysisNotFound(analysis_id)
    method = str(outcome.value.get("method") or "")
    if method != FMEA_METHOD:
        return MatrixMethodMismatch(analysis_id, method)
    every_node = store.list_nodes()
    visible_nodes, withheld = policy.filter_nodes(every_node)
    visible_ids = frozenset(str(node["node_id"]) for node in visible_nodes)
    scoped = [
        node for node in visible_nodes
        if str(node.get("node_type", "")) != FAILURE_MODE
        or str(node.get("analysis_id") or "") == analysis_id
    ]
    basis = read_basis()
    # Read under each element's one identity, so a reference made by a promoted element's proxy id counts
    # with those made by its original id; an element asked for by its proxy id is that element too.
    arch_refs = as_elements(store.list_arch_refs(), basis.identity)
    only = None if page.only_elements is None else {basis.identity.key(e) for e in page.only_elements}
    offered = [
        candidate.element_id for candidate in candidates(nodes=scoped, arch_refs=arch_refs)
        if only is None or candidate.element_id in only
    ]
    paged = page_after(offered, key=lambda element: (element,), limit=page.limit, cursor=page.cursor)
    failure_mode_ids = [
        str(node["node_id"]) for node in scoped if str(node.get("node_type", "")) == FAILURE_MODE
    ]
    stored = store.read_fmea_assessments(failure_mode_ids)
    every_edge = store.list_edges()
    grid = matrix_grid(
        nodes=scoped,
        edges=policy.filter_edges(every_edge, visible_ids),
        arch_refs=arch_refs,
        assessments={
            node_id: [FactorAssessment.from_row(row) for row in revisions]
            for node_id, revisions in stored.items()
        },
        basis=basis,
        only_elements=frozenset(paged.items),
        # Digests over the whole store where the reader sees part of it, so every reader holds a judgement to
        # the same picture (`WholeGraph`).
        whole=WholeGraph(every_node, every_edge) if withheld else None,
    )
    return AnalysisMatrix(
        analysis_id=analysis_id,
        rows=grid.rows,
        evidence=grid.evidence.payload(),
        next_cursor=paged.next_cursor,
        total=paged.total,
    )


def next_actions_cited(rows: Sequence[Mapping[str, object]]) -> dict[str, str]:
    """`NEXT_ACTIONS` narrowed to the keys these rows' cells and failure modes name, in its own order."""
    cited = {
        str(item.get("next_action_key") or "")
        for row in rows
        for cell in _cells_of(row)
        for item in (cell, *_failure_modes_of(cell))
    }
    return {key: sentence for key, sentence in NEXT_ACTIONS.items() if key in cited}


def summary_rows(rows: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Each row with its cells reduced to their standing; the row's own figures are kept.

    A projection of the full rows rather than a second assembly, so the two renderings cannot
    disagree about a state, a count or a band.
    """
    return [{**row, "cells": [_summary_cell(cell) for cell in _cells_of(row)]} for row in rows]


def _cells_of(row: Mapping[str, object]) -> Sequence[Mapping[str, object]]:
    cells = row["cells"]
    assert isinstance(cells, Sequence)
    return cells


def _failure_modes_of(cell: Mapping[str, object]) -> Sequence[Mapping[str, object]]:
    failure_modes = cell.get("failure_modes", ())
    assert isinstance(failure_modes, Sequence)
    return failure_modes


def _summary_cell(cell: Mapping[str, object]) -> dict[str, object]:
    failure_modes = _failure_modes_of(cell)
    projected = {**cell, "node_ids": [str(fm["node_id"]) for fm in failure_modes]}
    kept = SUMMARY_CELL_FIELDS if failure_modes else UNTOUCHED_SUMMARY_FIELDS
    return {name: projected[name] for name in kept}
