"""What a relation a diagram holds states at its two ends beyond its multiplicities: navigability and qualifiers.

A binary relation of a data-type diagram may say, at each end, whether it is navigable towards that end and which
qualifiers select at it (UML 2.5.1 §11.5). The qualifiers are stored as a list of `{name, type}` under
`src_qualifiers` and `tgt_qualifiers`; this module is the one reading of that list, for the renderer that draws a
qualifier box and for the reads that tell a reader what the line states.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EndQualifier:
    """One qualifier at a relation's end: its name, and its type where one is stated."""

    name: str
    type: str = ""


def end_qualifiers(raw: object) -> tuple[EndQualifier, ...]:
    """The qualifiers stored as *raw*, read tolerantly: an entry that is not a mapping naming something is skipped."""
    entries = raw if isinstance(raw, list) else []
    return tuple(
        EndQualifier(name=str(entry.get("name") or "").strip(), type=str(entry.get("type") or "").strip())
        for entry in entries
        if isinstance(entry, Mapping) and (str(entry.get("name") or "").strip() or str(entry.get("type") or "").strip())
    )
