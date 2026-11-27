"""The values a facet's field path names on a node: `lifeline_ids`, `attributes[].type.id`.

A segment ending `[]` steps into each item of a list; a leaf that is a list yields its items. Only
plain values (strings, numbers) are values — a mapping at the leaf is a shape, not a reference.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping


def values_at(record: Mapping[str, object], path: str) -> tuple[str, ...]:
    return tuple(_walk(record, tuple(path.split("."))))


def items_at(record: Mapping[str, object], collection: str) -> tuple[object, ...]:
    """The items of a list field, or nothing where the field is absent or not a list."""
    stated = record.get(collection)
    return tuple(stated) if isinstance(stated, list) else ()


def _walk(value: object, segments: tuple[str, ...]) -> Iterator[str]:
    if not segments:
        yield from _leaf(value)
        return
    if not isinstance(value, Mapping):
        return
    head, rest = segments[0], segments[1:]
    if head.endswith("[]"):
        for item in items_at(value, head[:-2]):
            yield from _walk(item, rest)
        return
    yield from _walk(value.get(head), rest)


def _leaf(value: object) -> Iterator[str]:
    match value:
        case bool() | None:
            return
        case str() | int() | float():
            if str(value):
                yield str(value)
        case list():
            for item in value:
                yield from _leaf(item) if not isinstance(item, list) else iter(())
        case _:
            return


#: What to do with one value a path names: keep it, replace it, or drop it (None).
type ValueRewrite = Callable[[str], str | None]


def rewrite_at(record: Mapping[str, object], path: str, rewrite: ValueRewrite) -> dict[str, object]:
    """`record` with every value at `path` rewritten. A dropped scalar loses the field that held it —
    for `attributes[].type.id`, the attribute's `type` — and a dropped list item leaves its list."""
    return _rewrite(record, tuple(path.split(".")), rewrite)


def _rewrite(record: Mapping[str, object], segments: tuple[str, ...], rewrite: ValueRewrite) -> dict[str, object]:
    head, rest = segments[0], segments[1:]
    copied = dict(record)
    if head.endswith("[]"):
        name = head[:-2]
        if isinstance(copied.get(name), list):
            copied[name] = [
                _rewrite(item, rest, rewrite) if isinstance(item, Mapping) and rest else item
                for item in items_at(copied, name)
            ]
        return copied
    stated = copied.get(head)
    if not rest:
        return _rewrite_leaf(copied, head, stated, rewrite)
    if isinstance(stated, Mapping):
        inner = _rewrite(stated, rest, rewrite)
        if len(rest) == 1 and rest[0] not in inner and rest[0] in stated:
            copied.pop(head)
        else:
            copied[head] = inner
    return copied


def _rewrite_leaf(
    copied: dict[str, object], key: str, stated: object, rewrite: ValueRewrite,
) -> dict[str, object]:
    match stated:
        case list():
            copied[key] = [
                kept for item in stated
                for kept in ((rewrite(str(item)),) if isinstance(item, str | int) else (item,))
                if kept is not None
            ]
        case str() | int() if not isinstance(stated, bool):
            replaced = rewrite(str(stated))
            if replaced is None:
                copied.pop(key)
            else:
                copied[key] = replaced
        case _:
            pass
    return copied
