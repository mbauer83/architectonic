"""Cleanup of broken references reads what the enterprise holds the way the verifier does, and says when the
checkout it reads is behind its remote. [B192, item 8]

A reference stands for an entity, a document or a diagram. Cleanup compared every reference with the
enterprise's entity ids only, so a reference to an enterprise document or diagram read as broken and was
deleted. And it read the enterprise checkout as it stands: one behind its remote can lack what the remote
holds, which the answer did not say.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.write.artifact_write.cleanup_broken_refs import cleanup_broken_refs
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


def test_the_answer_says_when_the_enterprise_checkout_is_behind_its_remote(tmp_path: Path) -> None:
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

    report = cleanup_broken_refs(engagement, enterprise, dry_run=True, awaiting_take_back={})

    assert report.enterprise_behind == 1
