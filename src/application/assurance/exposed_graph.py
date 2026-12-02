"""The assurance graph a reader may see: the one read every graph-shaped answer is computed over.

Stats, coverage, the risk register, the three method completeness profiles, the argument-completeness
pass and the GSN draft each read nodes and edges and report on them, naming the nodes they find. Each
of them used to assemble its own view, and five read the raw store: a gap list then named nodes of
another engagement, or above the reader's clearance, to anyone who could call the check. They read
this instead, so what a check can name is exactly what the listings show.

**Scoping is by node, and the edges follow.** ``analysis_id`` narrows the nodes, and the edge filter
keeps only edges whose both ends survived, so an edge leaving the analysis is excluded by the same
mechanism that hides an edge into a withheld node. An edge belongs to an analysis by way of its ends.

**Whether the graph is partial** is said, and nothing more. For one analysis, whether any of its nodes
was withheld — what the GSN draft has always said, because it decides ``publishable``. Across the
store, what every listing says: whether the reader is shown less than TLP:RED. Whether anything of the
whole store is withheld would tell a reader who sees one engagement that another holds content, which
no listing tells them. Neither form counts or names what is withheld.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.ports import AssuranceArchive, ConfidentialAssuranceStore

Record = dict[str, object]


@dataclass(frozen=True)
class ExposedGraph:
    """The nodes and edges one reader may see, and whether that is less than the scope asked for."""

    nodes: list[Record]
    edges: list[Record]
    visibility_limited: bool


def exposed_graph(
    store: ConfidentialAssuranceStore, policy: AssuranceExposurePolicy, *, analysis_id: str | None = None,
) -> ExposedGraph:
    """The graph `policy` admits, of the whole store or of the analysis `analysis_id` authored."""
    nodes, withheld = policy.filter_nodes(store.list_nodes(analysis_id=analysis_id))
    node_ids = frozenset(str(node["node_id"]) for node in nodes)
    limited = withheld > 0 if analysis_id is not None else policy.scope().visibility_limited
    return ExposedGraph(nodes, policy.filter_edges(store.list_edges(), node_ids), limited)


def exposed_baselines(
    store: ConfidentialAssuranceStore, archive: AssuranceArchive, policy: AssuranceExposurePolicy,
    *, analysis_id: str | None = None,
) -> list[Record]:
    """The sealed baselines `policy` admits — each follows the analysis it was sealed for — newest first,
    of the whole archive or of `analysis_id`."""
    visible_analyses, _withheld = policy.filter_analyses(store.list_analyses())
    visible_ids = frozenset(str(analysis["analysis_id"]) for analysis in visible_analyses)
    admitted = policy.filter_baselines(archive.list_baselines(), visible_ids)
    return admitted if analysis_id is None else [
        baseline for baseline in admitted if str(baseline.get("analysis_id") or "") == analysis_id
    ]
