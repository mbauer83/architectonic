"""What the read-side engine derives across a part-whole relationship, on a model the test writes.

Serving a part is serving the whole: a dependency that reaches a part reaches what the part belongs
to. Assignment is structural and does not lift that way — being assigned to one step of a process is
not being assigned to the process.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.domain.modules.module_catalog import ModuleCatalogBuilder
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.relationships.relationship_reachability import (
    DerivationBounds,
    DerivedRelationship,
    RelationshipDerivationRequest,
    derive_relationships,
)
from src.ontologies.archimate_4 import module

_COMPOSITION, _SERVING = "archimate-composition", "archimate-serving"
_ASSIGNMENT, _REALIZATION = "archimate-assignment", "archimate-realization"


def _entity(identifier: str, type_name: str) -> EntityRecord:
    return EntityRecord(
        artifact_id=identifier, artifact_type=type_name, name=identifier, version="1", status="draft",
        domain="common", subdomain="", path=Path("/entity"), keywords=(), extra={}, content_text="",
        display_blocks={}, display_label="", display_alias="",
    )


@dataclass
class _Model:
    entities: dict[str, EntityRecord] = field(default_factory=dict)
    connections: list[ConnectionRecord] = field(default_factory=list)

    def element(self, identifier: str, type_name: str) -> str:
        self.entities[identifier] = _entity(identifier, type_name)
        return identifier

    def relate(self, source: str, type_name: str, target: str) -> None:
        identifier = f"{source}-{type_name}-{target}"
        self.connections.append(
            ConnectionRecord(identifier, source, target, type_name, "1", "draft", Path("/connection"), {}, "")
        )

    def get_entity(self, artifact_id: str) -> EntityRecord | None:
        return self.entities.get(artifact_id)

    def get_connection(self, artifact_id: str) -> ConnectionRecord | None:
        return next((c for c in self.connections if c.artifact_id == artifact_id), None)

    def find_connections_for(
        self, entity_id: str, *, direction: str = "any", conn_type: str | None = None
    ) -> list[ConnectionRecord]:
        return [c for c in self.connections if entity_id in {c.source, c.target}]


def _derived(model: _Model, anchor: str, *, hops: int = 4) -> set[tuple[str, str, str, str]]:
    builder = ModuleCatalogBuilder()
    builder.register_ontology(module)
    request = RelationshipDerivationRequest(
        frozenset({anchor}), "either", "certain_only",
        DerivationBounds(max_hops=hops, max_relationships=200, time_budget_seconds=30.0),
    )
    found: tuple[DerivedRelationship, ...] = derive_relationships(
        request, read_access=model, registries=builder.build()
    ).relationships
    return {(r.source_id, r.connection_type, r.target_id, r.certainty) for r in found}


def _process_composing_a_function() -> _Model:
    model = _Model()
    model.element("whole", "process")
    model.element("part", "function")
    model.relate("whole", _COMPOSITION, "part")
    return model


def test_serving_a_part_is_serving_the_whole() -> None:
    model = _process_composing_a_function()
    model.element("x", "service")
    model.relate("x", _SERVING, "part")

    assert ("x", _SERVING, "whole", "certain") in _derived(model, "whole")


def test_serving_the_whole_is_found_from_the_serving_end_too() -> None:
    model = _process_composing_a_function()
    model.element("x", "service")
    model.relate("x", _SERVING, "part")

    assert ("x", _SERVING, "whole", "certain") in _derived(model, "x")


def test_serving_a_part_through_a_service_is_serving_the_whole() -> None:
    """The component serves the part only as a derivation — it is assigned to a function that realizes
    a service that serves the part — and that derived serving still reaches the whole."""
    model = _process_composing_a_function()
    for identifier, type_name in (("component", "role"), ("doing", "function"), ("offered", "service")):
        model.element(identifier, type_name)
    model.relate("component", _ASSIGNMENT, "doing")
    model.relate("doing", _REALIZATION, "offered")
    model.relate("offered", _SERVING, "part")

    assert ("component", _SERVING, "whole", "certain") in _derived(model, "whole", hops=5)


def test_assignment_to_a_part_is_not_assignment_to_the_whole() -> None:
    model = _process_composing_a_function()
    model.element("x", "role")
    model.relate("x", _ASSIGNMENT, "part")

    relating_the_two = {(s, t) for s, _, t, _ in _derived(model, "whole") | _derived(model, "x")}

    assert ("x", "whole") not in relating_the_two and ("whole", "x") not in relating_the_two
