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


def project_page(
    body: Mapping[str, object],
    fields: Sequence[str] | None,
    *,
    rows: str = "items",
    aliases: Mapping[str, str] = _NO_ALIASES,
) -> dict[str, object]:
    """A page body with each row under `rows` narrowed to `fields`; the rest of the body as it is.

    The envelope — the cursor, the total, a keyed table — is the page's, not a row's, so it is never
    projected. A body with no rows under `rows` (a refusal, a locked store, one record asked for by
    id) is answered unchanged, as is a row that is not a record.
    """
    listed = body.get(rows)
    if not fields or not isinstance(listed, list):
        return dict(body)
    narrowed = [project(row, fields, aliases=aliases) if isinstance(row, Mapping) else row for row in listed]
    return {**body, rows: narrowed}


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
    return page_body(ordered_page(records, page, by=by, direction=direction))


def ordered_page[R: Mapping[str, object]](
    records: Iterable[R],
    page: PageRequest,
    *,
    by: Sequence[str],
    direction: Direction = "ascending",
) -> Page[R]:
    """The page `records_page` answers, before it is a body: for a read that adds to the page's rows."""
    def position(record: R) -> SortKey:
        return tuple(_ordinal_text(record.get(field)) for field in by)

    ordered = sorted(records, key=position, reverse=direction == "descending")
    return page_after(ordered, key=position, limit=page.limit, cursor=page.cursor, direction=direction)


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
    rows: Sequence[Mapping[str, object]], *, family: str, field: str,
    keys: Mapping[tuple[str, str], str] | None = None,
) -> tuple[dict[str, str], list[dict[str, object]]]:
    """Each row's `field` text stated once in a table, and the rows naming it by `{field}_key`.

    A verifier's message is a template per rule, and a page of findings repeated it on every one. The
    text is keyed by `text_keys` over the row's `family` (a rule's code); `keys` is the keying of the
    whole collection where the page is one cut of it, so a sentence keys the same on every page. The
    table holds the texts this page's rows use. A row without `field` is left as it is.
    """
    def pair(row: Mapping[str, object]) -> tuple[str, str]:
        return (str(row[family]), str(row[field]))

    keyed = keys if keys is not None else text_keys(pair(row) for row in rows if field in row)
    slimmed = [
        {**{name: value for name, value in row.items() if name != field}, f"{field}_key": keyed[pair(row)]}
        if field in row else dict(row)
        for row in rows
    ]
    table = {keyed[pair(row)]: pair(row)[1] for row in rows if field in row}
    return table, slimmed


def hoisted_page_body[T](
    page: Page[T], rows: Sequence[Mapping[str, object]], *, keep: frozenset[str] = frozenset(),
) -> dict[str, object]:
    """`page_body` over `rows` (the page's items as rows), with what every row has alike in `every_row`."""
    common, slimmed = hoist_common(rows, keep=keep)
    body: dict[str, object] = {**page_body(page), "items": slimmed}
    return {**body, EVERY_ROW: common} if common else body
