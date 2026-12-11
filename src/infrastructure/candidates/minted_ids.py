"""The id a candidate gives an entity it creates, minted as the write path mints one.

A create names its element by an id from the moment it is recorded, so later edits, the target state and
the apply all name the same element. An id is minted here from the entity type's prefix and the name.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.application.identifier_allocator import get_default_allocator
from src.domain.modules.module_types import EntityTypeName
from src.infrastructure.app_bootstrap import get_module_registry


def with_minted_id(edit: Mapping[str, Any]) -> Mapping[str, Any]:
    """*edit*, or for a create that names no id, the create with one minted as the write path mints one."""
    if edit.get("op") != "create_entity" or edit.get("artifact_id"):
        return edit
    fields: Mapping[str, Any] = edit.get("fields") or {}
    minted = minted_entity_id(str(fields.get("artifact_type") or ""), str(fields.get("name") or ""))
    return {**edit, "artifact_id": minted}


def minted_entity_id(artifact_type: str, name: str) -> str:
    """A new id for an entity of *artifact_type* named *name*, minted as the write path mints one."""
    info = get_module_registry().find_entity_type(EntityTypeName(artifact_type))
    if info is None:
        raise ValueError(
            f"A new entity names its artifact_type, and {artifact_type!r} is not one: see the "
            "entity types `artifact_help` lists."
        )
    return str(get_default_allocator().allocate(prefix=info.prefix, name_hint=name))
