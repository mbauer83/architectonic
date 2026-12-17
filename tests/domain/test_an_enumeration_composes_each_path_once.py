"""One enumeration of derived relationships answers every request over a read, composing each path once.

`RelationshipEnumeration` grows its seed as requests arrive; each answer must be the one a fresh
`derive_relationships` over the same anchors gives, and no composition may be attempted twice.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from src.domain.modules.module_catalog import ModuleCatalogBuilder
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.relationships import relationship_enumerations as enumerations
from src.domain.relationships import relationship_reachability as reachability
from src.domain.relationships.relationship_enumerations import RelationshipEnumerations
from src.domain.relationships.relationship_reachability import (
    DerivationBounds,
    RelationshipDerivationRequest,
    RelationshipEnumeration,
    derive_relationships,
)
from src.domain.viewpoints.viewpoint_criteria import IncidentDirection
from src.ontologies.archimate_4 import module

# (source type, connection, target type) the ArchiMate catalogue permits, so a random graph composes.
_TRIPLES = (
    ("application-component", "archimate-assignment", "function"),
    ("function", "archimate-realization", "service"),
    ("service", "archimate-serving", "process"),
    ("service", "archimate-serving", "application-component"),
    ("application-component", "archimate-composition", "application-interface"),
    ("application-interface", "archimate-assignment", "service"),
    ("function", "archimate-access", "data-object"),
    ("function", "archimate-triggering", "function"),
    ("application-component", "archimate-aggregation", "application-component"),
    ("application-component", "archimate-specialization", "application-component"),
    ("business-actor", "archimate-assignment", "role"),
    ("role", "archimate-assignment", "process"),
    ("process", "archimate-realization", "service"),
    ("service", "archimate-serving", "role"),
    ("process", "archimate-flow", "process"),
    ("technology-node", "archimate-serving", "application-component"),
    ("application-component", "archimate-association", "process"),
)
_DIRECTIONS: tuple[IncidentDirection, ...] = ("outgoing", "incoming", "either")


def _entity(identifier: str, type_name: str) -> EntityRecord:
    return EntityRecord(
        artifact_id=identifier, artifact_type=type_name, name=identifier, version="1", status="draft",
        domain="application", subdomain="", path=Path("/entity"), keywords=(), extra={}, content_text="",
        display_blocks={}, display_label="", display_alias="",
    )


@dataclass
class _Graph:
    entities: dict[str, EntityRecord] = field(default_factory=dict)
    connections: list[ConnectionRecord] = field(default_factory=list)

    def get_entity(self, artifact_id: str) -> EntityRecord | None:
        return self.entities.get(artifact_id)

    def find_connections_for(
        self, entity_id: str, *, direction: str = "any", conn_type: str | None = None
    ) -> list[ConnectionRecord]:
        return [connection for connection in self.connections if entity_id in {connection.source, connection.target}]


def _graph(seed: int, per_type: int = 2, edges: int = 26) -> _Graph:
    chance = random.Random(seed)
    types = sorted({type_name for source, _, target in _TRIPLES for type_name in (source, target)})
    entities = {
        f"{type_name}-{index}": _entity(f"{type_name}-{index}", type_name)
        for type_name in types for index in range(per_type)
    }
    connections = []
    for index in range(edges):
        source_type, connection_type, target_type = chance.choice(_TRIPLES)
        source, target = f"{source_type}-{chance.randrange(per_type)}", f"{target_type}-{chance.randrange(per_type)}"
        if source != target:
            connections.append(ConnectionRecord(
                f"CON@{index:03d}", source, target, connection_type, "1", "draft", Path("/connection"), {}, "",
            ))
    return _Graph(entities, connections)


def _catalog():
    builder = ModuleCatalogBuilder()
    builder.register_ontology(module)
    return builder.build()


CATALOG = _catalog()


def _fresh(graph: _Graph, anchors: frozenset[str], direction: IncidentDirection, *, potential: bool, hops: int):
    request = RelationshipDerivationRequest(
        anchors, direction, "include_potential" if potential else "certain_only", DerivationBounds(hops, 100_000)
    )
    return derive_relationships(request, read_access=graph, registries=CATALOG)


def _enumeration(graph: _Graph, *, potential: bool, hops: int, now=lambda: 0.0) -> RelationshipEnumeration:
    return RelationshipEnumeration(
        "include_potential" if potential else "certain_only", hops, 100_000,
        read_access=graph, registries=CATALOG, now=now,
    )


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("potential", [False, True])
def test_every_answer_is_what_a_fresh_derivation_over_the_same_anchors_gives(seed: int, potential: bool) -> None:
    graph = _graph(seed)
    chance = random.Random(1000 + seed)
    names = sorted(graph.entities)
    first = frozenset(chance.sample(names, 2))
    grown = first | frozenset(chance.sample(names, 4))
    inside = frozenset(chance.sample(sorted(grown), 2))
    elsewhere = frozenset(chance.sample(names, 3))
    enumeration = _enumeration(graph, potential=potential, hops=4)
    answered = 0
    for anchors in (first, grown, inside, elsewhere, first):
        for direction in _DIRECTIONS:
            shared = enumeration.derive(anchors, direction, 60.0)
            fresh = _fresh(graph, anchors, direction, potential=potential, hops=4)
            assert shared == fresh, (sorted(anchors), direction)
            answered += len(fresh.relationships)
    assert answered, "the graph composes something, or this compares nothing"


def _counting_compositions(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    composed: list[int] = []
    compose = reachability.compose_either_way

    def counted(*args, **kwargs):  # type: ignore[no-untyped-def]
        composed.append(1)
        return compose(*args, **kwargs)

    monkeypatch.setattr(reachability, "compose_either_way", counted)
    return composed


def test_growing_the_seed_composes_only_what_the_new_anchors_add(monkeypatch: pytest.MonkeyPatch) -> None:
    graph = _graph(7)
    names = sorted(graph.entities)
    first, grown = frozenset(names[:2]), frozenset(names[:7])
    composed = _counting_compositions(monkeypatch)

    _fresh(graph, grown, "either", potential=True, hops=4)
    once = len(composed)
    composed.clear()
    enumeration = _enumeration(graph, potential=True, hops=4)
    enumeration.derive(first, "incoming", 60.0)
    enumeration.derive(grown, "either", 60.0)

    assert once, "a derivation over the grown seed composes something, or this measures nothing"
    assert len(composed) == once, "the two requests together compose what one derivation over the grown seed does"


def test_a_request_over_anchors_the_seed_holds_composes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    graph = _graph(3)
    names = sorted(graph.entities)
    enumeration = _enumeration(graph, potential=False, hops=4)
    enumeration.derive(frozenset(names[:8]), "either", 60.0)
    composed = _counting_compositions(monkeypatch)

    for anchor in names[:8]:
        for direction in _DIRECTIONS:
            enumeration.derive(frozenset({anchor}), direction, 60.0)

    assert composed == []


def test_an_enumeration_stopped_by_its_budget_starts_no_second_search(monkeypatch: pytest.MonkeyPatch) -> None:
    graph = _graph(5)
    names = sorted(graph.entities)
    clock = iter((0.0, 100.0))
    enumeration = _enumeration(graph, potential=True, hops=4, now=lambda: next(clock, 0.0))

    stopped = enumeration.derive(frozenset(names[:2]), "either", 1.0)
    composed = _counting_compositions(monkeypatch)
    later = enumeration.derive(frozenset(names[2:9]), "either", 60.0)

    assert stopped.truncated
    assert later.truncated, "a later answer from an incomplete enumeration says it may be incomplete"
    assert composed == [], "the budget is the enumeration's, not each request's"


def test_requests_with_the_same_bounds_over_one_read_share_one_enumeration(monkeypatch: pytest.MonkeyPatch) -> None:
    built: list[tuple[str, int]] = []
    enumeration = reachability.RelationshipEnumeration

    class Counted(enumeration):
        def __init__(self, certainty, max_hops, *args, **kwargs):  # type: ignore[no-untyped-def]
            built.append((certainty, max_hops))
            super().__init__(certainty, max_hops, *args, **kwargs)

    monkeypatch.setattr(enumerations, "RelationshipEnumeration", Counted)
    graph, other = _graph(1), _graph(2)
    held = RelationshipEnumerations()

    def ask(read: _Graph, anchors: frozenset[str], certainty: str, hops: int = 4):  # type: ignore[no-untyped-def]
        request = RelationshipDerivationRequest(anchors, "either", certainty, DerivationBounds(hops, 100_000))  # type: ignore[arg-type]
        return held.derive(request, read_access=read, registries=CATALOG)

    names = sorted(graph.entities)
    ask(graph, frozenset(names[:2]), "certain_only")
    ask(graph, frozenset(names[2:5]), "certain_only")
    assert built == [("certain_only", 4)]
    ask(graph, frozenset(names[:2]), "include_potential")
    ask(graph, frozenset(names[:2]), "certain_only", hops=3)
    ask(other, frozenset(names[:2]), "certain_only")
    assert built == [("certain_only", 4), ("include_potential", 4), ("certain_only", 3), ("certain_only", 4)]
    assert ask(graph, frozenset(names[2:5]), "certain_only") == _fresh(
        graph, frozenset(names[2:5]), "either", potential=False, hops=4
    )


def test_a_question_asked_of_its_anchors_alone_is_searched_once(monkeypatch: pytest.MonkeyPatch) -> None:
    searched: list[frozenset[str]] = []
    derive = enumerations.derive_relationships

    def counted(request, **kwargs):  # type: ignore[no-untyped-def]
        searched.append(request.anchors)
        return derive(request, **kwargs)

    monkeypatch.setattr(enumerations, "derive_relationships", counted)
    graph = _graph(4)
    names = sorted(graph.entities)
    held = RelationshipEnumerations()

    def alone(anchors: frozenset[str], direction: IncidentDirection):  # type: ignore[no-untyped-def]
        request = RelationshipDerivationRequest(anchors, direction, "certain_only", DerivationBounds(4, 100_000))
        return held.derive_alone(request, read_access=graph, registries=CATALOG)

    first = alone(frozenset(names[:1]), "incoming")
    again = alone(frozenset(names[:1]), "incoming")
    alone(frozenset(names[:1]), "outgoing")

    assert again == first == _fresh(graph, frozenset(names[:1]), "incoming", potential=False, hops=4)
    assert searched == [frozenset(names[:1]), frozenset(names[:1])], "once per question: anchors and direction"
