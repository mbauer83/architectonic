"""How a read answers with less than a whole record: the one `fields=` projector.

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
