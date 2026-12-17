"""A local derivation budget can leave an entity's selection undecided, and only its own search can."""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.application.viewpoints.evaluate_viewpoint import ViewpointExecutionRequest, evaluate_viewpoint
from src.domain.relationships.relationship_enumerations import RelationshipEnumerations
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

ANCHOR, ISOLATED = "financial-application", "isolated"


def _query(negation: str) -> ExecutableViewpointQuery:
    condition = IncidentConnectionCondition(
        direction="outgoing", traversal="derived", max_hops=3, negate=negation == "incident",
        connection_criteria=ConnectionCriteriaGroup(
            children=(AttributeCondition("type", "eq", ValueRef(literal="archimate-realization")),),
        ),
    )
    group = EntityCriteriaGroup(children=(condition,), negate=negation == "group")
    return ExecutableViewpointQuery(entity_criteria=EntityCriteriaGroup(children=(
        AttributeCondition("id", "in", ValueRef(literal=(ANCHOR, ISOLATED))),
        group,
    )))


def _store() -> Store:
    graph = derivation_examples.financial_application()
    return Store({**graph.entities, ISOLATED: entity(artifact_id=ISOLATED)}, graph.connections)


@pytest.mark.parametrize("negation", ["incident", "group", "none"])
def test_an_entity_the_shared_search_stopped_before_deciding_is_decided_by_a_search_of_its_own(
    monkeypatch: pytest.MonkeyPatch, negation: str,
) -> None:
    clock, cutting = 0.0, False

    def now() -> float:
        nonlocal clock
        clock += 2.0 if cutting else 0.0
        return clock

    real = RelationshipEnumerations.derive

    def cut(held, request: RelationshipDerivationRequest, **kwargs) -> DerivedRelationshipSet:  # type: ignore[no-untyped-def]
        nonlocal cutting
        cutting = True
        try:
            return real(held, request, **kwargs)
        finally:
            cutting = False

    # Only the execution's shared enumeration is cut off; each entity's own search runs to the end.
    monkeypatch.setattr(RelationshipEnumerations, "derive", cut)
    result = evaluate_viewpoint(
        ViewpointExecutionRequest(query=_query(negation)), catalog=ViewpointCatalog.empty(), read_access=_store(),
        registries=replace(REGISTRIES, derivation_catalog=derivation_examples.catalog()), index_generation=None,
        max_entities=50, max_connections=50, default_limit=50, timeout_seconds=1000.0, now=now,
    )

    assert tuple(row.id for row in result.entities) == ((ANCHOR,) if negation == "none" else (ISOLATED,))
    assert not any("undecided" in warning for warning in result.warnings)


@pytest.mark.parametrize("negation", ["incident", "group", "none"])
def test_local_derivation_timeout_leaves_selection_undecided(
    monkeypatch: pytest.MonkeyPatch, negation: str,
) -> None:
    anchor, isolated = ANCHOR, ISOLATED
    store = _store()
    registries = replace(REGISTRIES, derivation_catalog=derivation_examples.catalog())
    query = _query(negation)

    clock = 0.0
    clock_running = False
    cutoff_enabled = False

    def now() -> float:
        nonlocal clock
        if clock_running:
            clock += 2.0
        return clock

    def timed(real):  # type: ignore[no-untyped-def]
        def derive(held, request: RelationshipDerivationRequest, **kwargs) -> DerivedRelationshipSet:  # type: ignore[no-untyped-def]
            nonlocal clock_running
            clock_running = cutoff_enabled
            try:
                result = real(held, request, **kwargs)
                if clock_running and request.anchors == frozenset({anchor}):
                    assert result.truncated and not result.relationships
                return result
            finally:
                clock_running = False
        return derive

    # Every search stops at its first step once the cutoff is on: the execution's shared enumeration, and the
    # search an entity gets of its own when that stopped before deciding it. The isolated entity's own search
    # has nothing to step through, so it completes and decides it; the anchor's does not.
    monkeypatch.setattr(RelationshipEnumerations, "derive", timed(RelationshipEnumerations.derive))
    monkeypatch.setattr(RelationshipEnumerations, "derive_alone", timed(RelationshipEnumerations.derive_alone))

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
