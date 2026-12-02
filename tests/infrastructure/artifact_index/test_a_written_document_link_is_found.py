"""A link the document writers emit is one the link index finds: the writer and the reader as a pair.

The writers are `id_links_expanded` — a link written with an artifact id, stored as the relative path — and
`render_references`, the `References` section a bulk create writes. The reader is the index's link map, read
through an entity read. Each is tested against its own fixtures elsewhere; this asks whether they agree, over the
forms the id syntax permits: full and short id, with and without a `#section`, with and without a label.

Every repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.document_links import id_links_expanded
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.artifact_index.bootstrap import notify_paths_changed
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.write.artifact_write._document_text import render_references

TARGET = "REQ@1000000721.DlxRtt.round-trip-target"
SHORT = "REQ@1000000721.DlxRtt"
WRITTEN = "ADR@1000000722.DlxRtw.written-decision"
BODY = (
    "## Context\n\n"
    f"Full: [the target]({TARGET}). Short: [by its short id]({SHORT}).\n\n"
    "## Decision\n\n"
    f"Into a section: [its properties]({TARGET}#properties), and unlabelled: []({SHORT}#notes).\n\n"
    "## Consequences\n\nNone.\n"
)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-RTT" / "architecture-repository"
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    _write(
        root / ".arch-repo" / "documents" / "adr.json",
        '{\n  "abbreviation": "ADR",\n  "required_sections": ["Context", "Decision", "Consequences"]\n}\n',
    )
    _write(
        root / "model" / "motivation" / "requirement" / f"{TARGET}.md",
        f"---\nartifact-id: {TARGET}\nartifact-type: requirement\nname: Round Trip\nversion: 0.1.0\n"
        "status: active\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## Round Trip\n",
    )
    return root


def _listed(root: Path) -> list[tuple[str, str]]:
    repo = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    read = repo.read_artifact(TARGET, mode="full")
    assert read is not None
    found = read["referenced_in_documents"]
    assert isinstance(found, list)
    return [(row["section"], row["label"]) for row in found]


_EXPECTED = [
    ("Context", "the target"), ("Context", "by its short id"),
    ("Decision", "its properties"), ("Decision", "Round Trip"),
]


def test_a_document_created_with_id_links_is_found_through_each(repo: Path) -> None:
    result = mcp.artifact_create_document(
        doc_type="adr", title="Written decision", body=BODY, artifact_id=WRITTEN, dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result

    assert _listed(repo) == _EXPECTED


def test_the_id_link_writer_and_the_index_agree_on_every_permitted_form(repo: Path) -> None:
    target = repo / "model" / "motivation" / "requirement" / f"{TARGET}.md"
    document = repo / "docs" / "adr" / "deeper" / f"{WRITTEN}.md"
    stored = id_links_expanded(
        BODY, written_to=document.parent, path_of=lambda asked: target if asked in (TARGET, SHORT) else None,
    )
    shared_artifact_index(repo).refresh()
    _write(document, (
        f"---\nartifact-id: {WRITTEN}\nartifact-type: document\ndoc-type: adr\ntitle: Written decision\n"
        f"status: draft\nversion: 0.1.0\nlast-updated: '2026-01-01'\n---\n\n{stored}"
    ))

    notify_paths_changed([document])

    assert _listed(repo) == _EXPECTED


def test_a_references_section_is_found_under_its_heading(repo: Path) -> None:
    target = repo / "model" / "motivation" / "requirement" / f"{TARGET}.md"
    document = repo / "docs" / "adr" / f"{WRITTEN}.md"
    shared_artifact_index(repo).refresh()
    _write(document, (
        f"---\nartifact-id: {WRITTEN}\nartifact-type: document\ndoc-type: adr\ntitle: Written decision\n"
        f"status: draft\nversion: 0.1.0\nlast-updated: '2026-01-01'\n---\n\n## Context\n\nNone."
        + render_references(document, [target])
    ))

    notify_paths_changed([document])

    assert _listed(repo) == [("References", TARGET)]
