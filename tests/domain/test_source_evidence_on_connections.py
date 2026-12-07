"""A connection's metadata block carries the source-evidence keys, on every ArchiMate relationship."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.schema import clear_schema_cache
from src.application.verification._verifier_rules_schema import check_connection_metadata_schema
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.domain.repository.repo_default_source_evidence_schemata import (
    SOURCE_EVIDENCE_CONNECTION_TYPES,
    source_evidence_properties,
)
from src.domain.source_evidence.block import BLOCK_ATTRIBUTES
from src.infrastructure.app_bootstrap import process_runtime_catalogs


def test_the_types_are_every_archimate_relationship() -> None:
    connection_types = process_runtime_catalogs().ontology.all_connection_types()
    archimate = {name for name in connection_types if name.startswith("archimate-")}

    assert set(SOURCE_EVIDENCE_CONNECTION_TYPES) == archimate


@pytest.mark.parametrize("connection_type", SOURCE_EVIDENCE_CONNECTION_TYPES)
def test_every_relationship_declares_the_block(connection_type: str) -> None:
    schema = DEFAULT_SCHEMATA[f"connection-metadata.{connection_type}.schema.json"]

    assert schema["$id"] == f"connection-metadata.{connection_type}.schema.json"
    for attribute in BLOCK_ATTRIBUTES:
        assert schema["properties"][attribute] == source_evidence_properties()[attribute]


def test_influence_keeps_its_polarity() -> None:
    schema = DEFAULT_SCHEMATA["connection-metadata.archimate-influence.schema.json"]

    assert schema["properties"]["polarity"]["enum"] == ["positive", "negative"]


def test_a_shipped_repository_verifies_a_relations_block(tmp_path: Path) -> None:
    clear_schema_cache()
    schemata = tmp_path / ".arch-repo" / "schemata"
    schemata.mkdir(parents=True)
    name = "connection-metadata.archimate-serving.schema.json"
    (schemata / name).write_text(json.dumps(DEFAULT_SCHEMATA[name]), encoding="utf-8")
    result = VerificationResult(path=tmp_path / "x.outgoing.md", file_type="connection")

    check_connection_metadata_schema(
        {"Source Repository": "https://example.org/shop.git", "Source Paths": ["src/api.py#L4-L9"]},
        "archimate-serving", tmp_path, result, "here",
    )

    assert [issue.code for issue in result.issues] == ["W052"]
