"""A stored candidate holding operations the write path refuses, for tests of what its dry run says.

Recording refuses such an operation, so a test cannot record one. A stored candidate can still hold one:
recorded by a release before that rule, edited by hand in the repository, or overtaken by a change of the
ontology. This rewrites the stored record the way a hand edit does, past the service.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic_core import to_jsonable_python

from src.application.change_sets.candidate_recorded_form import dump_candidate, from_mapping, to_mapping
from src.infrastructure.candidates.repository import CandidateArchitectureStore

type RecordedOperations = list[dict[str, Any]]


def rewrite_stored_operations(root: Path, ref: str, rewrite: Callable[[RecordedOperations], None]) -> None:
    """Let *rewrite* change the recorded operations of the candidate *ref* in place, and store the result."""
    store = CandidateArchitectureStore(root)
    record = to_jsonable_python(to_mapping(store.require(ref)))
    rewrite(record["changes"]["operations"])
    store.path(ref).write_text(dump_candidate(from_mapping(record)), encoding="utf-8")
