"""How a read answers with less than a whole record: the `fields=` projector, a page body, no nulls.

A caller that names the keys it wants gets those keys, in the order it named them, and nothing it did
not ask for. A key the record does not carry is left out rather than refused: a projection over a
list of mixed records — entities and diagrams in one answer — names keys only some of them have.

Aliases are the caller's vocabulary, not this module's. A surface whose records answer to a second
name for a key (an artifact's `id` is its `artifact_id`) hands the mapping in, so the projector itself
names no surface's fields.

This is the one reader of a `fields=` argument. A tool or route passes the argument through to
`project`; it does not filter a record by the list itself.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from src.domain.paging import Page

_NO_ALIASES: Mapping[str, str] = MappingProxyType({})


def project(
    record: Mapping[str, object],
    fields: Sequence[str] | None,
    *,
    aliases: Mapping[str, str] = _NO_ALIASES,
) -> dict[str, object]:
    """`record` narrowed to `fields`, each resolved through `aliases`; the whole record when none are named."""
    if not fields:
        return dict(record)
    wanted = [aliases.get(name, name) for name in fields]
    return {name: record[name] for name in dict.fromkeys(wanted) if name in record}


def omit_nulls(value: object) -> object:
    """`value` with every null-valued key of every mapping in it left out, at any depth.

    A null in an answer is a field the record does not have: a hazard has no `uca_type`. Stating
    the absence on every row is bytes a reader pays for and learns nothing from. List members are
    kept as they are — a null in a sequence holds a position, and dropping it would move the rest.
    """
    if isinstance(value, Mapping):
        return {key: omit_nulls(member) for key, member in value.items() if member is not None}
    if isinstance(value, list | tuple):
        return [omit_nulls(member) for member in value]
    return value


def page_body[T](page: Page[T]) -> dict[str, object]:
    """A page as every transport answers it: `{items, next_cursor, total}`.

    `next_cursor` is always present, null on the last page, so a reader never asks whether it
    exists. A read adds its own envelope fields beside these three; it never renames them.
    """
    return {"items": list(page.items), "next_cursor": page.next_cursor, "total": page.total}
