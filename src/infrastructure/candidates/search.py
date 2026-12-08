"""Project the engagement's stored candidates into keyword search."""

from pathlib import Path

from src.application.artifacts.visibility import reader_scope
from src.domain.search_records import CandidateArchitectureSearchRecord
from src.infrastructure.candidates.repository import CandidateArchitectureStore


def candidate_search_records(root: Path | None) -> list[CandidateArchitectureSearchRecord]:
    if root is None or not reader_scope().admits("engagement", "candidate-architecture", ""):
        return []
    return [
        CandidateArchitectureSearchRecord(
            artifact_id=candidate.id,
            name=candidate.name,
            description=candidate.description,
            rationale=candidate.rationale,
            status=candidate.state,
        )
        for candidate in CandidateArchitectureStore(root).list()
    ]
