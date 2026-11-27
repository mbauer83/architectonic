"""The order of a collection of artifacts that has no order of its own: by artifact id.

Most listings a reader pages through — connections, diagrams, documents, icons, candidates — are a
set of records looked up by id, and the id is the total order a cursor continues after
(`src.domain.paging`). Stated once, so every transport cuts the same page of the same collection.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from src.domain.paging import SortKey


class Identified(Protocol):
    """A record a reader looks up by its artifact id."""

    @property
    def artifact_id(self) -> str: ...


def by_artifact_id(record: Identified) -> SortKey:
    """A record's place in a collection with no order of its own: its artifact id."""
    return (record.artifact_id,)


def row_by_artifact_id(row: Mapping[str, object]) -> SortKey:
    """A served row's place in a collection with no order of its own: its artifact id."""
    return (str(row.get("artifact_id", "")),)
