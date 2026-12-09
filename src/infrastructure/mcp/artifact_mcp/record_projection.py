"""What an artifact record answers to when a tool is asked for some of its fields.

One alias: `id` is an artifact's `artifact_id`, the name every list and search row carries it under.
Stated once here so the list, search and connection reads cannot each keep a copy that drifts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from types import MappingProxyType

from src.application.repository_confinement import is_enterprise_owned
from src.application.response_shaping import project
from src.domain.ontology_representation.artifact_types import ArtifactSummary

ARTIFACT_FIELD_ALIASES: Mapping[str, str] = MappingProxyType({"id": "artifact_id"})


def artifact_summary_fields(summary: ArtifactSummary, enterprise_root: Path) -> dict[str, object]:
    """The list and search fields for an indexed artifact."""
    fields = {key: value for key, value in asdict(summary).items() if key != "path"}
    if summary.record_type == "entity":
        fields["is_global"] = is_enterprise_owned(summary.path, enterprise_root)
    return fields


def project_artifact_record(record: Mapping[str, object], fields: Sequence[str] | None) -> dict[str, object]:
    """`record` narrowed to `fields`, where `id` names the artifact id."""
    return project(record, fields, aliases=ARTIFACT_FIELD_ALIASES)
