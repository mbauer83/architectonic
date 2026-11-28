"""Per-diagram and repository contribution dispatch, separated from ArtifactVerifier."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.application._diagram_entity_extraction import HeldRecordScope, held_record_scopes
from src.application.verification._duplicate_identity_rules import DuplicateStableIdContribution
from src.application.verification._exclusive_containment_rule import ExclusiveContainmentContribution
from src.application.verification._ordered_sequence_rule import OrderedSequenceContribution
from src.application.verification._orphan_attachment_schema_rule import OrphanAttachmentSchemaContribution
from src.application.verification._space_partition_rule import SpacePartitionContribution
from src.application.verification._structure_rules import check_declared_structure
from src.application.verification._undeclared_group_rule import UndeclaredGroupContribution
from src.application.verification._workspace_identity_rules import WorkspaceIdUniquenessContribution
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.diagrams.diagram_verification import RepositoryVerificationContext, RepositoryVerificationContribution

GENERIC_REPOSITORY_CONTRIBUTIONS: tuple[RepositoryVerificationContribution, ...] = (
    DuplicateStableIdContribution(),
    ExclusiveContainmentContribution(),
    OrderedSequenceContribution(),
    OrphanAttachmentSchemaContribution(),
    SpacePartitionContribution(),
    UndeclaredGroupContribution(),
    WorkspaceIdUniquenessContribution(),
)


class RegistryOnlyCandidateRepository:
    """Point-lookup CandidateRepository backed by VerifierStorePort; list_* returns []."""

    def __init__(self, store: object) -> None:
        self._store = store

    def get_entity(self, artifact_id: str) -> object:
        return self._store.get_entity(artifact_id)  # type: ignore[attr-defined]

    def get_diagram(self, artifact_id: str) -> object:
        return self._store.get_diagram(artifact_id)  # type: ignore[attr-defined]

    def list_entities(self, *, artifact_type: str | None = None, domain: str | None = None, status: str | None = None) -> list:  # noqa: E501
        return []

    def list_diagrams(self, *, diagram_type: str | None = None, status: str | None = None) -> list:
        return []

    def scope_for_path(self, path: Path) -> str:
        return self._store.scope_for_path(path)  # type: ignore[attr-defined]


def held_record_scopes_from_catalogs(catalogs: Any) -> dict[str, HeldRecordScope]:
    """Each diagram type's held-record scope, read from the runtime catalogs' diagram types."""
    return held_record_scopes(catalogs.diagram_types.all_diagram_types().items())


def build_candidate_repo(committed_repo_arg: object | None, registry: Any) -> object | None:
    if committed_repo_arg is not None:
        return committed_repo_arg
    if registry is not None:
        return RegistryOnlyCandidateRepository(registry._store)
    return None


def run_diagram_contributions(
    *,
    module: Any,
    candidate: Any,
    fm: dict,
    content: str,
    registry: Any,
    scope: str,
    runtime_catalogs: Any,
    result: VerificationResult,
    loc: str,
) -> None:
    from src.domain.diagrams.diagram_verification import BaseDiagramVerificationContext  # noqa: PLC0415
    from src.domain.repository.frontmatter import body_after_frontmatter  # noqa: PLC0415

    allowed_conns = (
        frozenset(registry.enterprise_connection_ids())
        if scope == "enterprise"
        else frozenset(registry.connection_ids())
    )
    allowed_ents = (
        frozenset(registry.enterprise_entity_ids())
        if scope == "enterprise"
        else frozenset(registry.entity_ids())
    )
    ctx = BaseDiagramVerificationContext(
        fm=fm,
        loc=loc,
        scope=scope,  # type: ignore[arg-type]
        diagram_id=str(fm.get("artifact-id", "")),
        allowed_connections=allowed_conns,
        allowed_entities=allowed_ents,
        catalogs=runtime_catalogs,
        type_references_blocking=getattr(runtime_catalogs, "datatype_type_references_blocking", True),
        body=body_after_frontmatter(content),
    )
    for contribution in module.diagram_verification_contributions():
        contribution.run(candidate, ctx, result)
    check_declared_structure(module, fm, result, loc)


def run_repository_contributions(
    *,
    candidate: Any,
    runtime_catalogs: Any,
    repo_path: Path,
    committed: Any = None,
) -> VerificationResult | None:
    if candidate is None or runtime_catalogs is None:
        return None

    ctx = RepositoryVerificationContext(
        committed=committed if committed is not None else candidate,
        candidate=candidate,
        location=str(repo_path),
        catalogs=runtime_catalogs,
        type_references_blocking=getattr(runtime_catalogs, "datatype_type_references_blocking", True),
    )
    result = VerificationResult(path=repo_path, file_type="diagram")
    for contrib in GENERIC_REPOSITORY_CONTRIBUTIONS:
        contrib.run(ctx, result)
    for mod in runtime_catalogs.diagram_types.all_diagram_types().values():
        for contrib in mod.repository_verification_contributions():
            contrib.run(ctx, result)
    return result if result.issues else None
