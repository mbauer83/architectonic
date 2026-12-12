"""Reading a ``specialization`` frontmatter / connection-metadata value as the ordered set
it now is. A concept may carry several specializations (ArchiMate §15.2); the on-disk value
is a bare scalar (every existing repo — one element, no migration) or a list.

One reader so every consumer — the verifier, rendering, styling, promotion — interprets the
value identically and cannot drift from the writer.
"""

from __future__ import annotations

from collections.abc import Sequence


def specialization_value_schema() -> dict[str, object]:
    """The JSON Schema of a ``specialization`` value, as the writer writes it and
    `applied_specialization_slugs` reads it: one slug, or a list of them. The frontmatter
    schema a repository holds declares the key with this; declared a string, every entity
    carrying two specializations warned that its own write was malformed."""
    return {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]}


def applied_specialization_slugs(raw: object) -> tuple[str, ...]:
    """The applied specialization slugs from a raw ``specialization`` value. A scalar reads
    as a one-element set; a list reads in order, de-duplicated, with blanks dropped; anything
    else is no specialization."""
    if isinstance(raw, str):
        return (raw,) if raw else ()
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        seen: dict[str, None] = {}
        for item in raw:
            if isinstance(item, str) and item and item not in seen:
                seen[item] = None
        return tuple(seen)
    return ()

