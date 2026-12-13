"""Cleanup of broken references reads what the enterprise holds the way the verifier does, and says when the
checkout it reads is behind its remote. [B192, item 8]

A reference stands for an entity, a document or a diagram. Cleanup compared every reference with the
enterprise's entity ids only, so a reference to an enterprise document or diagram read as broken and was
deleted. And it read the enterprise checkout as it stands: one behind its remote can lack what the remote
holds, which the answer did not say.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write.cleanup_broken_refs import (
    EnterpriseCheckoutBehind,
    cleanup_broken_refs,
)
from src.infrastructure.write.artifact_write.cleanup_broken_refs_command import main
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


# ── MCP: the same owner, the same answer, the same refusal ────────────────────────────────────────────────────


def _rest_answer(engagement: Path, enterprise: Path, *, dry_run: bool):
    from fastapi.testclient import TestClient

    from src.application.artifacts.repository import ArtifactRepository
    from src.application.artifacts.visibility import UNRESTRICTED
    from src.infrastructure.artifact_index import shared_artifact_index
    from src.infrastructure.rest.routers import state
    from src.infrastructure.rest.routers.connections.router import router
    from tests.support.api_app import build_api_app

    state.init_state(ArtifactRepository(shared_artifact_index(engagement), scope=UNRESTRICTED), engagement, enterprise)
    return TestClient(build_api_app(router)).post("/api/connections/cleanup-broken-refs", json={"dry_run": dry_run})


def _mcp_answer(engagement: Path, enterprise: Path, **arguments: object) -> dict[str, object]:
    from src.infrastructure.mcp.artifact_mcp.cleanup_tools import artifact_cleanup_broken_references

    return artifact_cleanup_broken_references(
        repo_root=str(engagement), enterprise_root=str(enterprise), **arguments,  # type: ignore[arg-type]
    )


def test_the_mcp_tool_is_on_the_write_mount_and_plans_by_default() -> None:
    import inspect

    from src.infrastructure.mcp.mcp_artifact_server import mcp_read, mcp_write

    tools = mcp_write._tool_manager._tools
    assert "artifact_cleanup_broken_references" in tools
    assert "artifact_cleanup_broken_references" not in mcp_read._tool_manager._tools
    from src.infrastructure.mcp.artifact_mcp.cleanup_tools import artifact_cleanup_broken_references

    assert inspect.signature(artifact_cleanup_broken_references).parameters["dry_run"].default is True


def test_the_mcp_dry_run_answers_as_rest_does_and_changes_nothing(tmp_path: Path) -> None:
    from src.application.response_shaping import omit_nulls

    engagement, enterprise = build_workflow_pair(tmp_path)
    reference = _reference(engagement, "GAR@1000000956.Gone.held-there", "REQ@1000000957.Gone.nowhere", "entity")

    planned = _mcp_answer(engagement, enterprise)
    rest = _rest_answer(engagement, enterprise, dry_run=True)

    assert rest.status_code == 200, rest.text
    # REST's contract states a null where MCP omits it, as every surface pair is compared.
    assert omit_nulls(planned) == omit_nulls(rest.json())
    assert planned["broken_grfs"] == ["GAR@1000000956.Gone.held-there"]
    assert planned["dry_run"] is True and planned["executed"] is False
    assert reference.is_file()


def test_the_mcp_real_run_removes_what_the_plan_named(tmp_path: Path) -> None:
    engagement, enterprise = build_workflow_pair(tmp_path)
    reference = _reference(engagement, "GAR@1000000958.Gone.held-there", "REQ@1000000959.Gone.nowhere", "entity")

    done = _mcp_answer(engagement, enterprise, dry_run=False)

    assert done["executed"] is True and done["dry_run"] is False
    assert not reference.exists()


@pytest.mark.parametrize("dry_run", [False, True], ids=["real-run", "dry-run"])
def test_the_mcp_tool_refuses_while_the_enterprise_checkout_is_behind(tmp_path: Path, dry_run: bool) -> None:
    engagement, enterprise = _behind_its_remote(tmp_path)
    reference = engagement / _REFERENCES / "GAR@1000000953.Remote.held-there.md"

    answer = _mcp_answer(engagement, enterprise, dry_run=dry_run)

    error = answer["error"]
    assert isinstance(error, dict)
    assert error["code"] == "conflict"
    assert "update the enterprise copy first" in str(error["message"])
    assert reference.is_file()


def test_the_commands_json_is_the_answer_rest_and_mcp_give(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from src.infrastructure.enterprise_review import change_notice_store

    engagement, enterprise = build_workflow_pair(tmp_path)
    _reference(engagement, "GAR@1000000958.Gone.held-there", "REQ@1000000959.Gone.nowhere", "entity")
    monkeypatch.setattr(change_notice_store, "awaiting_take_back_in", lambda *_: {})

    main(["--repo-root", str(engagement), "--enterprise-root", str(enterprise), "--json"])

    assert json.loads(capsys.readouterr().out) == _mcp_answer(engagement, enterprise)


def test_a_cleanup_that_fails_says_where_in_the_repository_not_where_on_the_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file the cleanup cannot change is reported by its repository path, and the operating system's own words
    about it do not carry the absolute one: the answer goes to a browser or an agent on another machine.

    Held by the walks' own question (`local_paths_in_answers`). The walks never see it, because a fixture
    deployment can always write its files, so the failure is injected here where the message is built.
    """
    from src.infrastructure.write.artifact_write import cleanup_broken_refs as cleanup  # noqa: PLC0415
    from tools.quality.local_paths_in_answers import finding, serving_machine_roots  # noqa: PLC0415

    engagement, enterprise = build_workflow_pair(tmp_path)
    reference = _reference(engagement, "GAR@1000000954.Gone.held-nowhere", "REQ@1000000955.Gone.gone", "entity")
    reference.with_suffix(".outgoing.md").write_text(
        "---\nsource-entity: GAR@1000000954.Gone.held-nowhere\nversion: 0.1.0\nstatus: draft\n---\n\n"
        "### archimate-association → REQ@1000000955.Gone.gone\n",
        encoding="utf-8",
    )

    def refused(path: Path, **_kwargs: object) -> None:
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(cleanup, "remove_file", refused)
    report = cleanup.cleanup_broken_refs(engagement, enterprise, dry_run=False, awaiting_take_back={})

    assert len(report.errors) == 2, report.errors
    assert any("model/motivation/global-artifact-reference/" in error for error in report.errors), report.errors
    answer = json.dumps(cleanup.cleanup_answer(report, dry_run=False))
    roots = tuple(sorted({*serving_machine_roots(), str(tmp_path), str(tmp_path.resolve())}, key=len, reverse=True))
    assert finding("artifact_cleanup_broken_references", answer, roots) is None
