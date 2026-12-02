"""Application services for analysis-scoped GSN drafting and publication records."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from src.application.verification.case_draft import draft_gsn
from src.domain.assurance.classification import TLP_ORDER, TLP_RED, is_publishable, most_sensitive, record_tlp

if TYPE_CHECKING:
    from src.application.assurance.exposed_graph import ExposedGraph
    from src.application.assurance.ports import AssuranceArchive, ConfidentialAssuranceStore


def _node(
    node_id: str,
    name: str,
    gsn_type: str,
    source_ids: list[str],
) -> dict[str, object]:
    return {
        "node_id": node_id,
        "name": name,
        "gsn_type": gsn_type,
        "source_assurance_ids": source_ids,
    }


def _diagram_entities(
    draft: dict[str, object],
    analysis: dict[str, object],
) -> dict[str, object]:
    top_value = draft["top_goal"]
    top = dict(top_value) if isinstance(top_value, Mapping) else {}
    sub_goals = _dict_list(draft["sub_goals"])
    strategies = _dict_list(draft["strategies"])
    solutions = _dict_list(draft["solutions"])

    nodes = [
        _node(
            str(top["node_id"]),
            str(top["claim"]),
            "goal",
            [str(item) for item in top.get("source_losses", [])],
        ),
        _node(
            "C-ANALYSIS",
            f"Analysis: {analysis.get('name', analysis.get('analysis_id', ''))}",
            "context",
            [],
        ),
    ]
    edges: list[dict[str, str]] = [
        {"source_id": str(top["node_id"]), "target_id": "C-ANALYSIS", "conn_type": "in-context-of"}
    ]
    strategies_by_hazard = {str(item["source_hazard"]): item for item in strategies}
    sub_goals_by_hazard = {str(item["source_hazard"]): item for item in sub_goals}
    added_solution_ids: set[str] = set()
    for hazard_id, goal in sub_goals_by_hazard.items():
        strategy = strategies_by_hazard[hazard_id]
        strategy_id = str(strategy["node_id"])
        goal_id = str(goal["node_id"])
        nodes.extend([
            _node(
                strategy_id,
                str(strategy["description"]),
                "strategy",
                [hazard_id, *_str_list(strategy.get("uca_ids"))],
            ),
            _node(goal_id, str(goal["claim"]), "goal", [hazard_id]),
        ])
        edges.extend([
            {"source_id": str(top["node_id"]), "target_id": strategy_id, "conn_type": "supported-by"},
            {"source_id": strategy_id, "target_id": goal_id, "conn_type": "supported-by"},
        ])
        constraint_ids = set(_str_list(strategy.get("constraint_ids")))
        for solution in solutions:
            if str(solution.get("constraint_id")) not in constraint_ids:
                continue
            solution_id = str(solution["node_id"])
            if solution_id in added_solution_ids:
                continue
            added_solution_ids.add(solution_id)
            nodes.append(
                _node(
                    solution_id,
                    str(solution["description"]),
                    "solution",
                    [str(solution["constraint_id"]), str(solution["evidence_id"])],
                )
            )
            edges.append({"source_id": goal_id, "target_id": solution_id, "conn_type": "supported-by"})
    return {"nodes": nodes, "edges": edges}


def _dict_list(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [dict(item) for item in value if isinstance(item, Mapping)]


def _str_list(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _effective_tlp(
    analysis: dict[str, object],
    nodes: list[dict[str, object]],
) -> str:
    """The level of a draft drawn from `analysis` and `nodes`: the most sensitive of them, a missing or
    unrecognised level counting as TLP:RED."""
    return most_sensitive([record_tlp(analysis), *(record_tlp(node) for node in nodes)]) or TLP_RED


def build_gsn_draft(
    store: ConfidentialAssuranceStore,
    *,
    analysis_id: str,
    graph: ExposedGraph,
) -> dict[str, object] | None:
    """The GSN draft of `analysis_id`, drawn from `graph` — what the reader may see of it."""
    analysis = store.get_analysis(analysis_id)
    if analysis is None:
        return None
    draft = draft_gsn(graph)
    effective_tlp = _effective_tlp(analysis, graph.nodes)
    return {
        "analysis": analysis,
        "draft": draft,
        "diagram_entities": _diagram_entities(draft, analysis),
        "effective_tlp": effective_tlp,
        "publishable": is_publishable(effective_tlp),
        "classification_order": list(TLP_ORDER),
    }


def record_publication(
    store: ConfidentialAssuranceStore,
    archive: AssuranceArchive,
    *,
    analysis_id: str,
    diagram_id: str,
    source_bindings: list[dict[str, str]],
    visible_node_ids: frozenset[str],
) -> dict[str, object]:
    """Record that `analysis_id`'s argument was published to `diagram_id`.

    Whether it may be published is decided over the whole analysis, not the publisher's view of it: an
    argument drawn without a withheld node still reasons over it. A binding is made only to a node in
    `visible_node_ids`, so the count answered cannot tell the publisher whether a node they may not
    see exists.

    A refusal states the level of what the publisher may see of the argument, where that alone forbids
    publication, and no level where only content outside their view does: the level of the whole would
    tell them how sensitive the content withheld from them is.
    """
    analysis = store.get_analysis(analysis_id)
    if analysis is None:
        return {"error": "analysis_not_found", "analysis_id": analysis_id}
    nodes = store.list_nodes(analysis_id=analysis_id)
    effective_tlp = _effective_tlp(analysis, nodes)
    if not is_publishable(effective_tlp):
        seen = _effective_tlp(analysis, [node for node in nodes if str(node.get("node_id")) in visible_node_ids])
        return {"error": "classification_not_publishable", "effective_tlp": None if is_publishable(seen) else seen}
    registered = 0
    for binding in source_bindings:
        assurance_id = binding.get("assurance_node_id", "")
        gsn_node_id = binding.get("gsn_node_id", "")
        if assurance_id not in visible_node_ids:
            continue
        store.register_arch_ref(assurance_id, f"{diagram_id}#nodes/{gsn_node_id}", "gsn-source")
        registered += 1
    archive.append(
        "PUBLISH_GSN",
        payload={
            "analysis_id": analysis_id,
            "diagram_id": diagram_id,
            "effective_tlp": effective_tlp,
            "binding_count": registered,
        },
    )
    return {"status": "published", "diagram_id": diagram_id, "binding_count": registered}


#: The ref type `record_publication` writes for each bound source node. Reading publications back is
#: a query over these: nothing stores a "publication" row, because a publication *is* the set of
#: bindings plus the diagram they point at.
GSN_SOURCE_REF_TYPE = "gsn-source"


def list_publications(
    store: ConfidentialAssuranceStore,
    *,
    analysis_id: str,
    visible_node_ids: frozenset[str] | None = None,
) -> list[dict[str, object]]:
    """Which GSN diagrams this analysis has been published to, and what each one bound.

    The inverse of :func:`record_publication`, derived rather than stored: a publication leaves
    ``gsn-source`` arch-refs on the nodes it bound and an archive entry recording the act. Grouping
    those refs by diagram reconstructs it, which is why recording and reading back cannot disagree —
    there is one fact, not two representations of it.

    ``visible_node_ids`` filters *before* grouping, not after. A publication whose only visible
    binding is filtered away must not be reported with a binding count that includes the ones the
    reader may not see: the count would be a disclosure, and a count of zero alongside a listed
    diagram would be a puzzle. A diagram with no visible bindings is therefore not listed at all.
    """
    published: dict[str, list[dict[str, str]]] = {}
    for node in store.list_nodes(analysis_id=analysis_id):
        node_id = str(node.get("node_id", ""))
        if visible_node_ids is not None and node_id not in visible_node_ids:
            continue
        for ref in store.list_arch_refs(assurance_node_id=node_id):
            if str(ref.get("ref_type")) != GSN_SOURCE_REF_TYPE:
                continue
            target = str(ref.get("arch_artifact_id", ""))
            diagram_id, _, local = target.partition("#")
            if not diagram_id:
                continue
            gsn_node_id = local.removeprefix("nodes/")
            published.setdefault(diagram_id, []).append(
                {"assurance_node_id": node_id, "gsn_node_id": gsn_node_id}
            )
    # Deterministic ordering: the caller pages and diffs these, and dict insertion order here follows
    # whatever order the store happened to return nodes in.
    return [
        {
            "diagram_id": diagram_id,
            "binding_count": len(bindings),
            "source_bindings": sorted(
                bindings, key=lambda b: (b["gsn_node_id"], b["assurance_node_id"])
            ),
        }
        for diagram_id, bindings in sorted(published.items())
    ]
