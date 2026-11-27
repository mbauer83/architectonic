"""What an artifact record answers to when a tool is asked for some of its fields.

One alias: `id` is an artifact's `artifact_id`, the name every list and search row carries it under.
Stated once here so the list, search and connection reads cannot each keep a copy that drifts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from src.application.response_shaping import project

ARTIFACT_FIELD_ALIASES: Mapping[str, str] = MappingProxyType({"id": "artifact_id"})


def project_artifact_record(record: Mapping[str, object], fields: Sequence[str] | None) -> dict[str, object]:
    """`record` narrowed to `fields`, where `id` names the artifact id."""
    return project(record, fields, aliases=ARTIFACT_FIELD_ALIASES)
