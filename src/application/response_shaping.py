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

from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType

from src.domain.paging import Direction, Page, PageRequest, SortKey, page_after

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


def _ordinal_text(value: object) -> str:
    """A field's value as text that sorts as the value does: a whole number zero-padded."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return f"{value:020d}"
    return "" if value is None else str(value)


def records_page(
    records: Iterable[Mapping[str, object]],
    page: PageRequest,
    *,
    by: Sequence[str],
    direction: Direction = "ascending",
) -> dict[str, object]:
    """One page of `records`, ordered by the fields `by` names, as every transport answers it.

    For a collection whose order is a few of its own fields — an id, or a name then an id. `by` must
    end in a field unique across the records, or the order has ties and a cursor skips them. A whole
    number is ordered as a number (a revision 10 after a revision 9), not as its digits.
    """
    def position(record: Mapping[str, object]) -> SortKey:
        return tuple(_ordinal_text(record.get(field)) for field in by)

    ordered = sorted(records, key=position, reverse=direction == "descending")
    return page_body(page_after(ordered, key=position, limit=page.limit, cursor=page.cursor, direction=direction))


def text_keys(texts: Iterable[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """A short key for each distinct (family, text), so a repeated sentence is stated once.

    A row that would repeat a sentence another row already carries — a verifier finding's message,
    which is one template per rule — names it by key instead, and the envelope states each key's text
    once (`{"messages": {key: text}}`). The first text of a family is keyed by the family itself (a
    rule's code); a family with several texts numbers the rest (`code.2`, `code.3`). Keys follow the
    order texts arrive in, so the same collection keys the same way on every page.
    """
    keys: dict[tuple[str, str], str] = {}
    per_family: dict[str, int] = {}
    for family, text in texts:
        if (family, text) in keys:
            continue
        seen = per_family.get(family, 0) + 1
        per_family[family] = seen
        keys[(family, text)] = family if seen == 1 else f"{family}.{seen}"
    return keys


#: The envelope key that states what every row of a page has alike.
EVERY_ROW = "every_row"


def hoist_common(
    rows: Sequence[Mapping[str, object]], *, keep: frozenset[str] = frozenset(),
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """What every row states alike, and the rows without it.

    A field identical on every row is a fact about the page, not about a row: an outbound
    connection list repeats its source on every line, a baseline listing its standing. It is stated
    once instead. `keep` names fields that stay on the row whatever they hold — an identity, which a
    reader looks a row up by. A page of fewer than two rows has nothing in common to hoist.
    """
    if len(rows) < 2:
        return {}, [dict(row) for row in rows]
    first, rest = rows[0], rows[1:]
    common = {
        key: value for key, value in first.items()
        if key not in keep and all(key in row and row[key] == value for row in rest)
    }
    return common, [{key: value for key, value in row.items() if key not in common} for row in rows]


def state_once(
    rows: Sequence[Mapping[str, object]], *, key: str, field: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    """Text rows repeat for the same `key`, stated once in a table keyed by it, and the rows without it.

    A verifier's message is a template per code, and a page of findings repeated it on every one. A
    `key` value goes to the table only where at least two rows carry it and all of them say the same
    `field`; a row whose text differs from its siblings' keeps its own, so nothing is lost. A reader
    finds a row's text under `table[row[key]]` where the row has none.
    """
    seen: dict[object, list[object]] = {}
    for row in rows:
        if key in row and field in row:
            seen.setdefault(row[key], []).append(row[field])
    table = {
        str(value): texts[0] for value, texts in seen.items()
        if len(texts) > 1 and all(text == texts[0] for text in texts)
    }
    return table, [
        {name: value for name, value in row.items() if not (name == field and str(row.get(key)) in table)}
        for row in rows
    ]


def hoisted_page_body[T](
    page: Page[T], rows: Sequence[Mapping[str, object]], *, keep: frozenset[str] = frozenset(),
) -> dict[str, object]:
    """`page_body` over `rows` (the page's items as rows), with what every row has alike in `every_row`."""
    common, slimmed = hoist_common(rows, keep=keep)
    body: dict[str, object] = {**page_body(page), "items": slimmed}
    return {**body, EVERY_ROW: common} if common else body
