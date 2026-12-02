"""What search indexes of a document's body: a stress analysis in draft holds its test set out.

A stressor is searched only as part of its analysis. While the analysis is a draft its test set is
held apart from the work it judges, and search is part of that work: a design stressor's words find
the analysis, a test stressor's do not, nor do the ticks of one or the verdicts on it. Once the
analysis leaves draft — accepted, rejected or superseded — the whole body is searched. The status is
both the gate and the trigger: a write that changes it re-reads the document, and with it this text.

Which row belongs to the test set is `rows`'s to say; where a row stands in the body is the table
reading's, and how a row is taken out of its table is the table owner's (`with_rows`). Nothing here
reads a table of its own.
"""

from __future__ import annotations

from functools import reduce

from src.application.artifacts.document_schema import DocumentSchema
from src.application.artifacts.document_sections import document_body
from src.application.artifacts.document_table_rows import TypedTable, read_document_tables
from src.application.stress_analysis.rows import held_apart, held_apart_row
from src.domain.markdown_table import with_rows
from src.domain.ontology_representation.artifact_types import DocumentRecord
from src.domain.repository.repo_default_stress_analysis import DRAFT, STRESS_ANALYSIS


def text_as_searched(document: DocumentRecord, schema: DocumentSchema | None) -> str:
    """The body of *document* as search indexes it, its type declared by *schema*.

    The whole body, except for a stress analysis in draft, whose test-set rows are left out.
    """
    if document.doc_type != STRESS_ANALYSIS or document.status != DRAFT or schema is None:
        return document.content_text
    return _without_test_set(document_body(document.content_text), document, schema)


def _without_test_set(body: str, document: DocumentRecord, schema: DocumentSchema) -> str:
    tables = read_document_tables(document.path, body, schema)
    held = held_apart(tables)

    def without_held_rows(text: str, table: TypedTable) -> str:
        removed = {at for at, row in enumerate(table.rows) if held_apart_row(table.spec.name, row, held)}
        return with_rows(text, table.held, removed=removed) if table.held is not None and removed else text

    # Last table first, so each removal leaves the lines of the tables above it where they were read.
    found = sorted(
        (table for table in tables.tables if table.held is not None),
        key=lambda table: table.held.first_line if table.held is not None else 0,
        reverse=True,
    )
    return reduce(without_held_rows, found, body)
