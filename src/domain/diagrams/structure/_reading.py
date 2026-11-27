"""Small readings the declaration reader shares: a condition, a cardinality, a severity, a class reference.

Tolerant in the way the ontology loader around it is: a malformed entry is skipped rather than
taking the type down, and the conformance suite is what notices a rule that did not load.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

from src.domain.diagrams.structure.facets import Condition, FacetSeverity


def condition_from(raw: object, holds: Literal["in", "not-in"] = "in") -> Condition | None:
    """`{field: [values]}` (or `{field: value}`) — one field per condition."""
    if not isinstance(raw, Mapping) or len(raw) != 1:
        return None
    ((field, values),) = raw.items()
    stated = values if isinstance(values, list) else [values]
    return Condition(
        field=str(field),
        values=frozenset(str(value).lower() for value in stated),
        holds=holds,
    )


def condition_of(entry: Mapping[str, object]) -> Condition | None:
    """The `when:` or `unless:` an entry states, if either."""
    return condition_from(entry.get("when")) or condition_from(entry.get("unless"), "not-in")


def cardinality_from(raw: object, default: tuple[int, int | None] = (1, 1)) -> tuple[int, int | None]:
    """`[min, max]` with `null` for unbounded, as `required_connections` has always written it."""
    if not isinstance(raw, Sequence) or isinstance(raw, str) or not raw:
        return default
    minimum = int(raw[0])
    maximum = int(raw[1]) if len(raw) > 1 and raw[1] is not None else None
    return minimum, maximum


def counted_from(entry: Mapping[str, object]) -> tuple[int, int | None]:
    """`exactly: n`, or `at_least`/`at_most`, as a field or reference cardinality."""
    exactly = entry.get("exactly")
    if isinstance(exactly, int):
        return exactly, exactly
    at_least, at_most = entry.get("at_least"), entry.get("at_most")
    return (at_least if isinstance(at_least, int) else 0, at_most if isinstance(at_most, int) else None)


def severity_from(entry: Mapping[str, object], default: FacetSeverity) -> FacetSeverity:
    match entry.get("severity"):
        case "warn":
            return "warn"
        case "refuse":
            return "refuse"
        case _:
            return default


def names_from(raw: object) -> tuple[str, ...]:
    if isinstance(raw, str):
        return (raw,)
    return tuple(str(item) for item in raw) if isinstance(raw, list) else ()


def expand_kinds(names: Sequence[str], class_members: Mapping[str, tuple[str, ...]]) -> tuple[str, ...]:
    """Kind names with each `@class` replaced by the kinds that declare it."""
    expanded = (
        class_members.get(name[1:], ()) if name.startswith("@") else (name,)
        for name in names
    )
    return tuple(dict.fromkeys(kind for group in expanded for kind in group))


def entries(raw: object) -> tuple[Mapping[str, object], ...]:
    return tuple(item for item in raw if isinstance(item, Mapping)) if isinstance(raw, list) else ()
