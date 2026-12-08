"""What still refers to a candidate, said to the one deleting it in what they may read.

A candidate is not deleted while another stacks on it or a stress analysis names it — as its naive
architecture, or in a verdict or an adaptation row. The refusal says what to deal with first, naming each
analysis its deleter may read. An analysis they may not read refers to it just as much, so it still refuses
the deletion; it is counted, never named (`candidate_reach`'s rule for what is outside a reader's reach).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from src.application.artifacts.document_table_rows import DocumentTables, tables_of_stored_document
from src.application.change_sets.candidate_architecture import CandidateArchitecture
from src.domain.artifact_id import canonical_entity_key
from src.domain.ontology_representation.artifact_types import DocumentRecord
from src.domain.repository.repo_default_stress_analysis import NAIVE_CANDIDATE

#: A row of an analysis that names a candidate: the table, and the column the candidate is named in.
_NAMING_COLUMNS = (("survival", "architecture"), ("adaptations", "candidate_architecture"))


def held_by(
    ref: str, candidates: Iterable[CandidateArchitecture], analyses: Iterable[DocumentRecord], root: Path,
    reads: Callable[[str], bool],
) -> str | None:
    """What still refers to the candidate *ref*, in a sentence that says what to do, or None.

    *reads* says whether the deleter may read an analysis.
    """
    key = canonical_entity_key(ref)
    stacked = sorted(c.id for c in candidates if c.parent_id and canonical_entity_key(c.parent_id) == key)
    if stacked:
        verb = "stacks" if len(stacked) == 1 else "stack"
        return f"{', '.join(stacked)} {verb} on it. Delete what stacks on it first."
    analyses = list(analyses)
    naming = [doc for doc in analyses if canonical_entity_key(str(doc.extra.get(NAIVE_CANDIDATE) or "")) == key]
    if naming:
        return f"it is the naive architecture of {_named(naming, reads)}. Delete the analysis first."
    rows = [
        (doc, f"{table} {row.row_id}")
        for doc in analyses
        for table, column in _NAMING_COLUMNS
        for row in _rows_of(tables_of_stored_document(doc.path, doc.doc_type, [root]), table)
        if canonical_entity_key(str(row.cells[column].value if column in row.cells else "")) == key
    ]
    if rows:
        read = [f"{doc.artifact_id} ({where})" for doc, where in rows if reads(doc.artifact_id)]
        outside = len({doc.artifact_id for doc, _where in rows if not reads(doc.artifact_id)})
        return (
            f"an analysis names it in {_and(read, outside)}. Remove or re-point those rows first, so no "
            "verdict or adaptation names a candidate that is gone."
        )
    return None


def _named(analyses: list[DocumentRecord], reads: Callable[[str], bool]) -> str:
    read = sorted(doc.artifact_id for doc in analyses if reads(doc.artifact_id))
    return _and(read, len(analyses) - len(read))


def _and(named: list[str], outside: int) -> str:
    """*named*, and how many more are outside the reader's reach."""
    more = [f"{outside} {'analysis' if outside == 1 else 'analyses'} outside your reach"] if outside else []
    return ", ".join([*named, *more])


def _rows_of(tables: DocumentTables, name: str) -> tuple[Any, ...]:
    table = tables.table(name)
    return tuple(table.rows) if table else ()
