"""The assurance graph a reader may see: the one read every graph-shaped answer is computed over.

Stats, coverage, the risk register, the three method completeness profiles, the argument-completeness
pass and the GSN draft each read nodes and edges and report on them, naming the nodes they find. Each
of them used to assemble its own view, and five read the raw store: a gap list then named nodes of
another engagement, or above the reader's clearance, to anyone who could call the check. They read
this instead, so what a check can name is exactly what the listings show.

**Scoping is by node, and the edges follow.** ``analysis_id`` narrows the nodes to the analysis's
working set — what it authored and what it drew in from another analysis (`analysis_working_set`) —
and the edge filter keeps only edges whose both ends survived, so an edge leaving the analysis is
excluded by the same mechanism that hides an edge into a withheld node. An edge belongs to an
analysis by way of its ends. Scoped to the authored nodes alone, a UCA concerning a control action
another analysis identified lost that edge and was reported as concerning none.

**A check holds an analysis to account for what it authored** (`own_nodes`). A borrowed node is in
the graph so that an edge to it counts; whether it is itself complete is its author's question.

**Whether the graph is partial** is said, and nothing more. For one analysis, whether any of its nodes,
authored or borrowed, was withheld — what the GSN draft has always said, because it decides
``publishable``. Across the store, what every listing says: whether the reader is shown less than
TLP:RED. Whether anything of the whole store is withheld would tell a reader who sees one engagement
that another holds content, which no listing tells them. Neither form counts or names what is withheld.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.ports import AssuranceArchive, ConfidentialAssuranceStore
from src.application.assurance.working_set import analysis_working_set

Record = dict[str, object]


@dataclass(frozen=True)
class ExposedGraph:
    """The nodes and edges one reader may see, and whether that is less than the scope asked for."""

    nodes: list[Record]
    edges: list[Record]
    visibility_limited: bool
    #: The nodes the analysis asked for authored, where one was; None over the whole store, where
    #: every node is its own.
    authored_node_ids: frozenset[str] | None = None

    @property
    def own_nodes(self) -> list[Record]:
        """The nodes a completeness check asks its questions of: all of them, less any merely borrowed."""
        if self.authored_node_ids is None:
            return self.nodes
        return [node for node in self.nodes if str(node["node_id"]) in self.authored_node_ids]


def exposed_graph(
    store: ConfidentialAssuranceStore, policy: AssuranceExposurePolicy, *, analysis_id: str | None = None,
) -> ExposedGraph:
    """The graph `policy` admits, of the whole store or of what the analysis `analysis_id` reasons over."""
    if analysis_id is not None:
        working_set = analysis_working_set(store, policy, analysis_id)
        return ExposedGraph(
            working_set.nodes, working_set.edges, working_set.visibility_limited, working_set.authored_node_ids,
        )
    nodes, _held_back = policy.filter_nodes(store.list_nodes())
    node_ids = frozenset(str(node["node_id"]) for node in nodes)
    return ExposedGraph(nodes, policy.filter_edges(store.list_edges(), node_ids), policy.scope().visibility_limited)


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
