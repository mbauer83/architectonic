"""`Lifecycle State` is declared on the kinds that carry source evidence, in its shipped vocabulary."""

from __future__ import annotations

import pytest

from src.domain.repository.repo_default_attribute_schemata import LIFECYCLE_STATE_ENUM
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.domain.repository.repo_default_source_evidence_schemata import (
    SOURCE_EVIDENCE_CONNECTION_TYPES,
    SOURCE_EVIDENCE_ENTITY_TYPES,
)


@pytest.mark.parametrize("kind", SOURCE_EVIDENCE_ENTITY_TYPES)
def test_every_structure_and_behaviour_kind_declares_it(kind: str) -> None:
    declared = DEFAULT_SCHEMATA[f"attributes.{kind}.schema.json"]["properties"]["Lifecycle State"]

    assert declared["enum"] is LIFECYCLE_STATE_ENUM


def test_the_shipped_vocabulary_is_kept() -> None:
    assert LIFECYCLE_STATE_ENUM == ["Planned", "In Development", "Active", "Deprecated", "Retired"]


@pytest.mark.parametrize("kind", ["requirement", "goal", "capability", "principle", "business-object"])
def test_motivation_strategy_and_business_objects_do_not_carry_it(kind: str) -> None:
    schema = DEFAULT_SCHEMATA.get(f"attributes.{kind}.schema.json", {"properties": {}})

    assert "Lifecycle State" not in schema["properties"]


@pytest.mark.parametrize("connection_type", SOURCE_EVIDENCE_CONNECTION_TYPES)
def test_a_relationship_does_not_carry_it(connection_type: str) -> None:
    schema = DEFAULT_SCHEMATA[f"connection-metadata.{connection_type}.schema.json"]

    assert "Lifecycle State" not in schema["properties"]


def test_the_component_profiles_keep_their_own_declaration() -> None:
    for slug in ("service", "module", "endpoint"):
        declared = DEFAULT_SCHEMATA[f"attributes.application-component.{slug}.schema.json"]["properties"]

        assert declared["Lifecycle State"]["description"] == "Portfolio lifecycle stage of this component."
