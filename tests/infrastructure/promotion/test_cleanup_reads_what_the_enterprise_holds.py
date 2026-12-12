"""Cleanup of broken references reads what the enterprise holds the way the verifier does, and says when the
checkout it reads is behind its remote. [B192, item 8]

A reference stands for an entity, a document or a diagram. Cleanup compared every reference with the
enterprise's entity ids only, so a reference to an enterprise document or diagram read as broken and was
deleted. And it read the enterprise checkout as it stands: one behind its remote can lack what the remote
holds, which the answer did not say.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write.cleanup_broken_refs import (
    EnterpriseCheckoutBehind,
    cleanup_broken_refs,
    main,
)
from tests.support.git_workflow_fixtures import build_workflow_pair, git, write_entity
from tests.support.typed_table_documents import adr_in

_REFERENCES = Path("model") / "motivation" / "global-artifact-reference"


def _reference(engagement: Path, reference_id: str, stands_for: str, kind: str) -> Path:
    path = engagement / _REFERENCES / f"{reference_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nartifact-id: {reference_id}\nartifact-type: global-artifact-reference\n"
        f"global-artifact-id: {stands_for}\nglobal-artifact-type: {kind}\nname: \"Held There\"\n"
        "version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\n---\n\n## Held There\n",
        encoding="utf-8",
    )
    return path


def test_a_reference_to_an_enterprise_document_is_not_broken(tmp_path: Path) -> None:
    engagement, enterprise = build_workflow_pair(tmp_path)
    document = adr_in(enterprise, "decide-things")
    document_id = document.name.removesuffix(".md")
    _reference(engagement, "GAR@1000000951.DocRef.held-there", document_id, "document")

    report = cleanup_broken_refs(engagement, enterprise, dry_run=True, awaiting_take_back={})

    assert report.broken_grfs == []


def _behind_its_remote(tmp_path: Path) -> tuple[Path, Path]:
    """An engagement whose enterprise checkout is one commit behind its remote, and a reference to what only the
    remote holds — which reads as broken here."""
    engagement, enterprise = build_workflow_pair(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    git(tmp_path, "clone", "-q", git(enterprise, "remote", "get-url", "origin").strip(), str(elsewhere))
    git(elsewhere, "config", "user.email", "elsewhere@example.invalid")
    git(elsewhere, "config", "user.name", "Elsewhere")
    write_entity(elsewhere, "REQ@1000000952.Else.held-on-the-remote", "Held On The Remote")
    git(elsewhere, "add", "-A")
    git(elsewhere, "commit", "-q", "-m", "on the remote")
    git(elsewhere, "push", "-q", "origin", "HEAD:main")
    git(enterprise, "fetch", "-q", "origin")
    _reference(engagement, "GAR@1000000953.Remote.held-there", "REQ@1000000952.Else.held-on-the-remote", "entity")
    return engagement, enterprise


@pytest.mark.parametrize("dry_run", [False, True], ids=["real-run", "dry-run"])
def test_cleanup_refuses_while_the_enterprise_checkout_is_behind_its_remote(tmp_path: Path, dry_run: bool) -> None:
    """A reference to what only the remote holds reads as broken until the checkout is brought up to it, so a
    cleanup run then would delete it. The real run refuses, and its dry run refuses for the same reason."""
    engagement, enterprise = _behind_its_remote(tmp_path)
    reference = engagement / _REFERENCES / "GAR@1000000953.Remote.held-there.md"

    with pytest.raises(EnterpriseCheckoutBehind, match="update the enterprise copy first") as refused:
        cleanup_broken_refs(engagement, enterprise, dry_run=dry_run, awaiting_take_back={})

    assert refused.value.behind == 1
    assert "1 commit behind its remote" in str(refused.value)
    assert reference.is_file()


def test_an_up_to_date_checkout_is_cleaned_and_answers_it_stands_level(tmp_path: Path) -> None:
    engagement, enterprise = build_workflow_pair(tmp_path)
    _reference(engagement, "GAR@1000000954.Gone.held-there", "REQ@1000000955.Gone.nowhere", "entity")

    report = cleanup_broken_refs(engagement, enterprise, dry_run=False, awaiting_take_back={})

    assert report.broken_grfs == ["GAR@1000000954.Gone.held-there"]
    assert report.enterprise_behind == 0


def test_the_route_refuses_as_a_conflict(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from src.application.artifacts.repository import ArtifactRepository
    from src.application.artifacts.visibility import UNRESTRICTED
    from src.infrastructure.artifact_index import shared_artifact_index
    from src.infrastructure.rest.routers import state
    from src.infrastructure.rest.routers.connections.router import router
    from tests.support.api_app import build_api_app

    engagement, enterprise = _behind_its_remote(tmp_path)
    state.init_state(ArtifactRepository(shared_artifact_index(engagement), scope=UNRESTRICTED), engagement, enterprise)

    answer = TestClient(build_api_app(router)).post("/api/connections/cleanup-broken-refs", json={"dry_run": True})

    assert answer.status_code == 409, answer.text
    assert "update the enterprise copy first" in answer.text


def test_the_command_refuses_and_says_why(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    engagement, enterprise = _behind_its_remote(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        main(["--repo-root", str(engagement), "--enterprise-root", str(enterprise), "--execute"])

    assert stopped.value.code == 1
    assert "update the enterprise copy first" in capsys.readouterr().err
