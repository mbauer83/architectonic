"""The derivation path key — `id1@fwd|id2@rev|…` — written and read in one place.

A path key names a witness path: the connections a derived relationship steps along, in order, each
with the way it is walked — `fwd` along the connection, `rev` against it. It is stored in a diagram's
`view_derivations` (`included_paths`, `excluded_paths`, the keys of `path_provenance`) and inside a
derived relationship's synthetic id, and it is read back to re-derive the relationship, to tell a
drifted path from a broken one, and to know which connections a diagram records.

A connection id may itself carry `@` (`A---B@@serving`), so a step's orientation is what follows its
*last* `@`, and nothing else is one. A step without an orientation is not a step: the key it is in is
malformed (`read_path_key` answers None) — and still names its connection (`connections_named`), so a
reading of what a key records never loses an id to a typo in the orientation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

#: The way a step walks its connection: along it, or against it.
Orientation: TypeAlias = Literal["fwd", "rev"]

#: What joins the steps of a key.
STEP_SEPARATOR = "|"
#: What joins a step's connection id to its orientation.
ORIENTATION_SEPARATOR = "@"
_ORIENTATIONS: frozenset[str] = frozenset({"fwd", "rev"})


@dataclass(frozen=True, slots=True)
class PathStep:
    """One connection of a witness path, and the way it is walked."""

    connection_id: str
    orientation: Orientation

    @property
    def reversed(self) -> bool:
        return self.orientation == "rev"


def path_key(steps: tuple[PathStep, ...] | list[PathStep]) -> str:
    """The canonical key of a path of *steps*."""
    return STEP_SEPARATOR.join(f"{step.connection_id}{ORIENTATION_SEPARATOR}{step.orientation}" for step in steps)


def read_path_key(key: str) -> tuple[PathStep, ...] | None:
    """The steps *key* names, in order; None where it is empty or a step lacks its connection or orientation."""
    steps = tuple(_step(part) for part in key.split(STEP_SEPARATOR)) if key else ()
    if not steps or any(step is None for step in steps):
        return None
    return tuple(step for step in steps if step is not None)


def connections_named(key: str) -> tuple[str, ...]:
    """Every connection id *key* names, in order, whether or not the key is well formed."""
    return tuple(
        step.connection_id if (step := _step(part)) is not None else part
        for part in key.split(STEP_SEPARATOR) if part
    )


def _step(part: str) -> PathStep | None:
    connection_id, separator, orientation = part.rpartition(ORIENTATION_SEPARATOR)
    if not connection_id or not separator or orientation not in _ORIENTATIONS:
        return None
    return PathStep(connection_id, "fwd" if orientation == "fwd" else "rev")
