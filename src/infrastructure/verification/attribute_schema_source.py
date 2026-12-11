"""The effective attribute schema an entity of a repository is verified against, asked by type.

The same resolution the entity schema endpoint and the verifier use — base type, bound profiles, the
specialization's own — so whatever holds property values before an entity does (a scratchpad note, a
candidate's operation) is told about them what the entity will be told.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from src.application.verification.typed_property_values import AttributeSchemaSource


def repository_attribute_schema(repo_root: Path) -> AttributeSchemaSource:
    """Where the attribute schema of an element type of *repo_root* comes from."""
    def schema_of(element_type: str, specializations: Sequence[str]) -> Mapping[str, Any] | None:
        from src.application.artifacts.schema import (  # noqa: PLC0415
            compute_effective_attribute_schema,
        )
        from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415

        catalogs = process_runtime_catalogs()
        schema, _conflicts = compute_effective_attribute_schema(
            repo_root,
            element_type,
            list(specializations) or [""],
            specialization_catalog=catalogs.specializations,
            profile_registry=catalogs.profiles,
        )
        return schema

    return schema_of
