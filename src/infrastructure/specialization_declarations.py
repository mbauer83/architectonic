"""Load repo-local specialization declarations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import yaml  # type: ignore[import-untyped]

from src.domain.ontology_representation.specializations import (
    SpecializationCatalog,
    merge_declared_catalogs,
    specialization_catalog_from_mapping,
)
from src.domain.yaml_documents import parse_yaml

SPECIALIZATIONS_FILENAME = "specializations.yaml"


def specialization_declarations_path(repo_root: Path) -> Path:
    return repo_root / ".arch-repo" / SPECIALIZATIONS_FILENAME


def load_specialization_catalog_file(repo_root: Path, module_alias: str) -> SpecializationCatalog:
    path = specialization_declarations_path(repo_root)
    if not path.exists():
        return SpecializationCatalog.empty()
    try:
        loaded: Any = parse_yaml(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid specialization declarations in {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"Invalid specialization declarations in {path}: top-level YAML value must be a mapping")
    return specialization_catalog_from_mapping(cast(dict[str, Any], loaded), module_alias=module_alias)


def load_specialization_catalog_for_repos(
    module_alias: str,
    *,
    enterprise_root: Path | None,
    engagement_root: Path | None,
) -> SpecializationCatalog:
    """Both tiers' declarations as one catalog; a slug both declare stops the load, naming both files."""
    return merge_declared_catalogs(*(
        (str(specialization_declarations_path(root)), load_specialization_catalog_file(root, module_alias))
        for root in (enterprise_root, engagement_root) if root is not None
    ))
