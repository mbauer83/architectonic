"""A test's own assurance content as the graph a reader cleared for all of it sees.

The method checks, the argument pass, the GSN draft and the promotion preflight read an `ExposedGraph`,
never the store. A test of what a check finds, rather than of what a reader may see, reads its store
through the one function that builds that graph, with a policy that withholds nothing.
"""

from __future__ import annotations

from typing import Any

from src.application.assurance.exposed_graph import ExposedGraph, exposed_graph
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.domain.assurance.classification import TLP_RED

#: Cleared for everything, and reading every engagement: nothing is withheld.
SEES_EVERYTHING = AssuranceExposurePolicy(TLP_RED, True)


def whole_graph(store: Any, *, analysis_id: str | None = None) -> ExposedGraph:
    """Every node of `store` (or of `analysis_id`) and every edge between them."""
    return exposed_graph(store, SEES_EVERYTHING, analysis_id=analysis_id)


def graph_of(nodes: list[dict[str, object]], edges: list[dict[str, object]]) -> ExposedGraph:
    """Records a test made, as a graph nothing was withheld from."""
    return ExposedGraph(nodes, edges, visibility_limited=False)
