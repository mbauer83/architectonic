"""A diagram edit refused because it takes away something other diagrams still refer to (E334).

The repository-scoped verifier contributions run over a candidate holding the edited diagram beside
the committed repository; one that is not valid is the refusal. Only an edit that restates the
diagram's elements can take one away, so only such an edit asks.
"""

from __future__ import annotations

from pathlib import Path

from src.application.candidate_repository import CandidateRepository, candidate_with
from src.application.verification._verifier_contribution_runner import (
    held_record_scopes_from_catalogs,
    run_repository_contributions,
)
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.ontology_representation.artifact_types import DiagramRecord

from ._diagram_group_move import _verification_to_dict
from .types import WriteResult


def refused_for_reference_impact(
    edited: DiagramRecord,
    *,
    committed_repo: CandidateRepository,
    verifier: ArtifactVerifier,
    repo_root: Path,
    warnings: list[str],
) -> WriteResult | None:
    """The refusal for *edited* where the committed repository's other diagrams still use what it removed."""
    catalogs = getattr(verifier, "_catalogs", None)
    scopes = held_record_scopes_from_catalogs(catalogs) if catalogs is not None else {}
    candidate = candidate_with(committed_repo, changed_diagrams=[edited], record_scopes=scopes)
    result = run_repository_contributions(
        candidate=candidate, committed=committed_repo, runtime_catalogs=catalogs, repo_path=repo_root,
    )
    if result is None or result.valid:
        return None
    return WriteResult(
        wrote=False, path=edited.path, artifact_id=edited.artifact_id, content=None, warnings=warnings,
        verification=_verification_to_dict(edited.path, result),
    )
