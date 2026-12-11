"""Which items of a staged batch were refused, so every refusal is reported and none twice.

A batch commits whole or not at all, and it is staged apart from the repository, so an item refused
early costs nothing by letting the later ones be tried: nothing staged is published. Stopping at the
first refusal meant a batch with four unwritable items took four calls to say so, each reason visible
only after the one before it was fixed.

The one item not worth trying is one that names what a refused item would have made: it would be
refused for the artifact being absent, which restates the first refusal as a second cause. Such an
item says which item it waits on instead.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from src.domain.artifact_id import stable_id
from src.domain.provisional_reference import alias_of

#: The fields by which an item names an artifact it needs to exist, singly or as a list.
_NAMING_FIELDS = (
    "artifact_id", "source_entity", "target_entity", "entity_ids_used", "connection_ids_used", "entity_refs",
)
_CREATING_OPS = frozenset({"create_entity", "create_document", "create_diagram"})

#: How an artifact is named inside a batch: by the alias its creating item states, or by its stable id.
_ALIAS, _ID = "alias", "id"
type _Name = tuple[str, str]


class RefusedItems:
    """The refused items of one batch, and what each would have made."""

    def __init__(self) -> None:
        self._count = 0
        self._unmade: dict[_Name, int] = {}

    def __bool__(self) -> bool:
        return self._count > 0

    def refuse(self, index: int, item: dict[str, Any]) -> None:
        """Record that item *index* was refused, with the alias and the id it would have been known by."""
        self._count += 1
        if item.get("op") not in _CREATING_OPS:
            return
        alias, given = item.get("_ref"), item.get("artifact_id")
        made = ((_ALIAS, alias) if isinstance(alias, str) and alias else None, _identity(given))
        for name in made:
            if name is not None:
                self._unmade.setdefault(name, index)

    def awaited_by(self, item: dict[str, Any]) -> int | None:
        """The refused item *item* names the product of, or None when it depends on none."""
        own = _identity(item.get("artifact_id")) if item.get("op") in _CREATING_OPS else None
        return next(
            (self._unmade[name] for name in _named(item) if name != own and name in self._unmade), None,
        )


def awaiting_result(op: str, awaited: int, *, dry_run: bool, operation_id: str) -> dict[str, object]:
    """What an item says when it was not tried because the item it depends on was refused."""
    return {
        "op": op,
        "error": f"Skipped because it names what item {awaited} of this batch would have created, and that "
                 "item was refused",
        "wrote": False,
        "dry_run": dry_run,
        "operation_id": operation_id,
    }


def verification_refusal(staged: dict[str, object]) -> str:
    """Why a staged item was not written, where the write answered with findings instead of raising.

    The item's own errors, by code. Without them the item read as rolled back for another item's sake, and
    a caller looking for the cause found none.
    """
    verification = staged.get("verification")
    issues: list[object] = verification.get("issues", []) if isinstance(verification, dict) else []
    errors = [
        f"{issue.get('code')}: {issue.get('message')}"
        for issue in issues if isinstance(issue, dict) and issue.get("severity") == "error"
    ]
    return " ".join(errors) or "The write path did not write this item and named no finding."


def _named(item: dict[str, Any]) -> Iterator[_Name]:
    for field in _NAMING_FIELDS:
        stated = item.get(field)
        for value in stated if isinstance(stated, list) else (stated,):
            name = _reference(value)
            if name is not None:
                yield name


def _reference(value: object) -> _Name | None:
    if not isinstance(value, str):
        return None
    alias = alias_of(value)
    return (_ALIAS, alias) if alias is not None else _identity(value)


def _identity(value: object) -> _Name | None:
    return (_ID, stable_id(value)) if isinstance(value, str) and "@" in value else None
