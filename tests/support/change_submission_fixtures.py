"""An engagement that records a change against promoted enterprise content and submits it for review.

Real repositories with a local bare remote, built by `git_workflow_fixtures`: the engagement records an
edit to a promoted requirement the way an author does, and the submission replays it onto a working
branch of the enterprise checkout and publishes that branch. Shared by the tests of submitting and of
reviewing what was submitted, which are two ends of the same branch.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.write.artifact_write.change_submission import submit_changes
from src.infrastructure.write.artifact_write.entity_edit import edit_entity
from tests.support.git_workflow_fixtures import (
    ENT_ENTITY_ID,
    build_workflow_pair,
    git,
    valid_entity_md,
    write_entity,
)
from tests.support.review_branch_fixtures import fresh_clone

#: An artifact the enterprise repository gains on `main` after a review branch was cut from it.
LANDED_ON_MAIN_ID = "REQ@1000000606.Main.landed-on-main-after-the-fork"

#: A second promoted artifact, so a submission can carry a set rather than one change.
OTHER_ID = "REQ@1000000605.WfTwo.a-second-enterprise-requirement"


@pytest.fixture()
def submission_workspace(tmp_path: Path):  # noqa: ANN201
    """An engagement and an enterprise checkout with two promoted requirements a change can be recorded against."""
    engagement, enterprise = build_workflow_pair(tmp_path)
    (enterprise / "model" / "motivation" / "requirement" / f"{OTHER_ID}.md").write_text(
        valid_entity_md(OTHER_ID, "A Second Enterprise Requirement"), encoding="utf-8"
    )
    git(enterprise, "add", "model")
    git(enterprise, "commit", "-m", "a second promoted artifact")
    git(enterprise, "push", "origin", "main")
    index = combined_artifact_index(engagement, enterprise)
    index.refresh()
    repo = ArtifactRepository(index, scope=UNRESTRICTED)
    try:
        yield engagement, enterprise, repo
    finally:
        index.close()


def deps(repo: ArtifactRepository):  # noqa: ANN201
    registry = ArtifactRegistry(repo._store)  # noqa: SLF001 — the write path is handed one
    return registry, build_artifact_verifier(registry, catalogs=process_runtime_catalogs())


def record_a_change(
    engagement: Path, repo: ArtifactRepository, summary: str, *, target: str = ENT_ENTITY_ID
) -> str:
    """Edit the promoted artifact the way an author does, which records a change."""
    registry, verifier = deps(repo)
    result = edit_entity(
        repo_root=engagement, registry=registry, verifier=verifier,
        clear_repo_caches=lambda _p: repo.refresh(), artifact_id=target, repo=repo,
        dry_run=False, summary=summary,
    )
    repo.refresh()
    assert result.artifact_id is not None
    return result.artifact_id


def submit(engagement: Path, enterprise: Path, repo: ArtifactRepository, *ids: str):  # noqa: ANN201
    registry, verifier = deps(repo)
    return submit_changes(
        ids, repo=repo, enterprise_root=enterprise, registry=registry, verifier=verifier,
        clear_repo_caches=lambda _p: repo.refresh(),
    )


def reviewer_clone(enterprise: Path, tmp_path: Path) -> Path:
    """A second clone of the enterprise remote: the deployment that reviews what the first submitted.

    Cloned by `fresh_clone`, which gives the clone a committer of its own: a runner with no global git
    identity refuses the reviewer's commits otherwise.
    """
    return fresh_clone(enterprise, tmp_path / "reviewer")


def main_moves_on(clone: Path) -> None:
    """`main` gains an artifact on the remote after the review branch was cut: another set accepted.

    In `clone`, which must be on `main`; the remote-tracking refs are refreshed afterwards.
    """
    write_entity(clone, LANDED_ON_MAIN_ID, "Landed On Main After The Fork")
    git(clone, "add", "model")
    git(clone, "commit", "-q", "-m", "the enterprise repository's own work")
    git(clone, "push", "-q", "origin", "main")
    git(clone, "fetch", "-q", "origin")
