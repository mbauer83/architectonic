"""A local derivation budget can leave an entity's selection undecided."""

from __future__ import annotations

from dataclasses import replace

import pytest

import src.domain.viewpoints.viewpoint_criteria_evaluation as criteria_evaluation
from src.application.viewpoints.evaluate_viewpoint import ViewpointExecutionRequest, evaluate_viewpoint
from src.domain.relationships.relationship_reachability import DerivedRelationshipSet, RelationshipDerivationRequest
from src.domain.viewpoints.viewpoint_criteria import (
    AttributeCondition,
    ConnectionCriteriaGroup,
    EntityCriteriaGroup,
    IncidentConnectionCondition,
    ValueRef,
)
from src.domain.viewpoints.viewpoints import ExecutableViewpointQuery, ViewpointCatalog
from tests.application.viewpoints._fixtures import REGISTRIES, Store, entity
from tests.fixtures.viewpoints import derivation_examples


@pytest.mark.parametrize("negation", ["incident", "group", "none"])
def test_local_derivation_timeout_leaves_selection_undecided(
    monkeypatch: pytest.MonkeyPatch, negation: str,
) -> None:
    graph = derivation_examples.financial_application()
    anchor, isolated = "financial-application", "isolated"
    store = Store({**graph.entities, isolated: entity(artifact_id=isolated)}, graph.connections)
    registries = replace(REGISTRIES, derivation_catalog=derivation_examples.catalog())
    condition = IncidentConnectionCondition(
        direction="outgoing", traversal="derived", max_hops=3, negate=negation == "incident",
        connection_criteria=ConnectionCriteriaGroup(
            children=(AttributeCondition("type", "eq", ValueRef(literal="archimate-realization")),),
        ),
    )
    group = EntityCriteriaGroup(children=(condition,), negate=negation == "group")
    query = ExecutableViewpointQuery(entity_criteria=EntityCriteriaGroup(children=(
        AttributeCondition("id", "in", ValueRef(literal=(anchor, isolated))),
        group,
    )))

    clock = 0.0
    clock_running = False
    cutoff_enabled = False
    real_derive = criteria_evaluation.derive_relationships

    def now() -> float:
        nonlocal clock
        if clock_running:
            clock += 2.0
        return clock

    def derive(request: RelationshipDerivationRequest, **kwargs) -> DerivedRelationshipSet:
        nonlocal clock_running
        clock_running = cutoff_enabled and request.anchors == frozenset({anchor})
        try:
            result = real_derive(request, **kwargs)
            if clock_running:
                assert result.truncated and not result.relationships
            return result
        finally:
            clock_running = False

    monkeypatch.setattr(criteria_evaluation, "derive_relationships", derive)

    def run():
        return evaluate_viewpoint(
            ViewpointExecutionRequest(query=query), catalog=ViewpointCatalog.empty(), read_access=store,
            registries=registries, index_generation=None, max_entities=50, max_connections=50,
            default_limit=50, timeout_seconds=1000.0, now=now,
        )

    complete = run()
    assert tuple(row.id for row in complete.entities) == ((anchor,) if negation == "none" else (isolated,))
    assert not any("undecided" in warning for warning in complete.warnings)

    cutoff_enabled = True
    partial = run()
    assert tuple(row.id for row in partial.entities) == (() if negation == "none" else (isolated,))
    assert any(
        "1 entity" in warning and "undecided" in warning and "archimate-realization" in warning
        for warning in partial.warnings
    )
