"""A repository named only on the backend command line has the same tier throughout a write."""

from collections.abc import Callable
from pathlib import Path

import pytest

from src.application.access.acting import acting_as
from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope, writing_with
from src.application.mutation_authorization import MutationRequest, RepositoryWrite
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.domain.identity.principal import LOCAL_USER
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.backend.server_roots import resolve_server_roots
from src.infrastructure.concurrency.serial_execution_queue import SerialExecutionQueue
from src.infrastructure.workspace.mutation_gate import WorkspaceMutationGate
from src.infrastructure.write.artifact_write.batch_transaction import commit_staged_repo, create_staging_repo
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root, assert_enterprise_write_root
from src.infrastructure.write.artifact_write.promote_schema_check import check_promotion_schema_compatibility
from src.infrastructure.write.authorized_mutation_executor import AuthorizedMutationExecutor
from src.infrastructure.write.workspace_authorization import WorkspaceAuthorizationSnapshots


@pytest.fixture
def roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    monkeypatch.chdir(tmp_path)
    for name in ("ARCH_REPO_ROOT", "ARCH_ENTERPRISE_ROOT", "ARCH_MCP_WORKSPACE"):
        monkeypatch.delenv(name, raising=False)
    engagement, enterprise = resolve_server_roots("project-model", "shared-library")
    assert engagement is not None and enterprise is not None
    engagement.mkdir()
    enterprise.mkdir()
    return engagement, enterprise


def _run_enterprise_write(roots: tuple[Path, Path], operation: Callable[[], None]) -> None:
    engagement, enterprise = roots
    gate = WorkspaceMutationGate()
    snapshots = WorkspaceAuthorizationSnapshots(
        engagement_root=engagement, enterprise_root=enterprise, admin_mode=True, read_only=False, gate=gate,
    )
    queue = SerialExecutionQueue("test-cli-override")
    executor = AuthorizedMutationExecutor(
        snapshots, submitter=lambda _name, actor, job: queue.submit(actor, job), gate=gate,
    )
    try:
        with acting_as(LOCAL_USER):
            executor.run(
                MutationRequest("enterprise_admin_authoring", RepositoryWrite(enterprise)),
                operation,
                operation_name="probe",
            )
    finally:
        queue.shutdown()


def test_index_uses_the_cli_override(roots: tuple[Path, Path]) -> None:
    index = combined_artifact_index(*roots)
    try:
        assert index.scope_for_path(roots[1]) == "enterprise"
    finally:
        index.close()


@pytest.mark.parametrize("admin", [False, True])
def test_write_guards_use_the_cli_override(roots: tuple[Path, Path], admin: bool) -> None:
    def guard() -> None:
        if admin:
            assert_enterprise_write_root(roots[1])
        else:
            with pytest.raises(ValueError, match="Refusing to write to enterprise"):
                assert_engagement_write_root(roots[1])

    _run_enterprise_write(roots, guard)


@pytest.mark.parametrize("log_one_file", [False, True], ids=["one-file", "transaction"])
def test_publication_uses_the_cli_override(roots: tuple[Path, Path], log_one_file: bool) -> None:
    _, enterprise = roots
    directory, stage = create_staging_repo(enterprise)
    relative = Path("model/motivation/requirement/probe.md")
    dest = stage / relative
    dest.parent.mkdir(parents=True)
    dest.write_text("---\nartifact-type: requirement\n---\n", encoding="utf-8")

    def publish() -> None:
        commit_staged_repo(
            live_root=enterprise, staged_root=stage, touched_paths={dest},
            rebuild_index=lambda _: None, log_one_file=log_one_file,
        )

    try:
        with writing_with(lambda: VisibilityScope.of([Readable("enterprise", "entity")])):
            _run_enterprise_write(roots, publish)
        assert (enterprise / relative).is_file()
    finally:
        directory.cleanup()


def test_promotion_schema_check_uses_the_cli_override(roots: tuple[Path, Path]) -> None:
    _, enterprise = roots
    schemas = enterprise / ".arch-repo" / "schemata"
    schemas.mkdir(parents=True)
    (schemas / "frontmatter.diagram.schema.json").write_text('{"required": ["name"]}', encoding="utf-8")
    index = combined_artifact_index(*roots)
    try:
        errors = check_promotion_schema_compatibility(
            entity_ids=[], has_diagrams=True, document_ids=[],
            registry=ArtifactRegistry(index), repo=ArtifactRepository(index, scope=UNRESTRICTED),
        )
        assert any("engagement repo missing schema" in error for error in errors)
    finally:
        index.close()
