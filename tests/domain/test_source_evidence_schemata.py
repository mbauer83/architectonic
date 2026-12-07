"""The source-evidence block is one fragment, declared on the kinds that correspond to source.

The kinds are listed in the shipped data and held here to what the ontology's element classes say:
active structure and behaviour outside strategy and motivation, plus `data-object` and `artifact`.
"""

from __future__ import annotations

import re

import jsonschema  # type: ignore[import-untyped]
import pytest

from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.domain.repository.repo_default_source_evidence_schemata import (
    SOURCE_EVIDENCE_ENTITY_TYPES,
    source_evidence_properties,
)
from src.domain.source_evidence.block import BLOCK_ATTRIBUTES, FULL_COMMIT_HASH_PATTERN
from src.infrastructure.app_bootstrap import process_runtime_catalogs


def _base(kind: str) -> dict:
    return DEFAULT_SCHEMATA[f"attributes.{kind}.schema.json"]


def test_the_kinds_are_what_the_ontology_classes_say() -> None:
    ontology = process_runtime_catalogs().ontology
    acting = ontology.entity_types_with_class("active-structure-element") | ontology.entity_types_with_class(
        "behavior-element"
    )
    outside = ontology.entity_types_with_class("strategy-behavior-element") | ontology.entity_types_with_class(
        "motivation-element"
    )

    assert set(SOURCE_EVIDENCE_ENTITY_TYPES) == (acting - outside) | {"data-object", "artifact"}


@pytest.mark.parametrize("kind", SOURCE_EVIDENCE_ENTITY_TYPES)
def test_every_kind_declares_the_whole_block(kind: str) -> None:
    properties = _base(kind)["properties"]

    for attribute in BLOCK_ATTRIBUTES:
        assert properties[attribute] == source_evidence_properties()[attribute], (kind, attribute)


def test_a_kind_keeps_what_its_base_schema_declared_before() -> None:
    assert "Telemetry" in _base("application-component")["properties"]
    assert {"Provenance", "Sensitivity"} <= set(_base("data-object")["properties"])


@pytest.mark.parametrize("kind", ["requirement", "goal", "capability", "stakeholder", "resource"])
def test_motivation_and_strategy_kinds_do_not_carry_it(kind: str) -> None:
    schema = DEFAULT_SCHEMATA.get(f"attributes.{kind}.schema.json", {"properties": {}})

    assert not set(BLOCK_ATTRIBUTES) & set(schema["properties"])


def test_the_service_profile_keeps_its_repository_declaration() -> None:
    service = DEFAULT_SCHEMATA["attributes.application-component.service.schema.json"]["properties"]

    assert service["Source Repository"] == source_evidence_properties()["Source Repository"]


@pytest.mark.parametrize(
    ("revision", "admitted"),
    [
        ("0123456789abcdef0123456789abcdef01234567", True),
        ("0123456", False),
        ("v0.13.0", False),
        ("main", False),
        ("0123456789ABCDEF0123456789ABCDEF01234567", False),
    ],
)
def test_a_revision_is_a_full_commit_hash(revision: str, admitted: bool) -> None:
    validator = jsonschema.Draft202012Validator(source_evidence_properties()["Source Revision"])
    errors = list(validator.iter_errors(revision))

    assert (not errors) is admitted
    assert bool(re.match(FULL_COMMIT_HASH_PATTERN, revision)) is admitted
