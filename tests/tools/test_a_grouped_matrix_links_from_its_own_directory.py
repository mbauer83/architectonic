"""A matrix kept in a diagram-collection group links to what it names from its own directory.

Rewriting a grouped matrix's table computed every link from the ungrouped diagrams directory, so each
link in a matrix one level down pointed one level short (`../../projects/…` where `../../../projects/…`
was meant) and the verifier reported every row and column as an unresolvable link (W155). A new
matrix is written ungrouped, which is why creating one never showed it.

Stated over the pair that has to agree — the writer that composes the link and the file system the
link is read against — for both kinds of link the table makes: to an entity and to another diagram.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp

_LINK = re.compile(r"\]\(([^)]+)\)")
_ENTITY = "REQ@1778000020.gmtx.grouped-requirement"
_OTHER_DIAGRAM = "MAT@1778000021.gmtx.other-matrix"
_MATRIX = "MAT@1778000022.gmtx.grouped-matrix"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    entity = root / "model" / "motivation" / "requirement" / f"{_ENTITY}.md"
    entity.parent.mkdir(parents=True)
    entity.write_text(
        f"---\nartifact-id: {_ENTITY}\nartifact-type: requirement\nname: Grouped Requirement\n"
        "version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\n---\n\n"
        "<!-- §content -->\n\n## Grouped Requirement\n\nScenery.\n",
        encoding="utf-8",
    )
    return root


def _table(*tokens: str) -> str:
    return "| | X |\n|---|---|\n" + "".join(f"| {token} | ✓ |\n" for token in tokens)


def _write_matrix(repo: Path, artifact_id: str, markdown: str) -> None:
    result = mcp.artifact_create_matrix(
        name=artifact_id, matrix_markdown=markdown, artifact_id=artifact_id, dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result


def _unresolved_links(path: Path) -> list[str]:
    links = _LINK.findall(path.read_text(encoding="utf-8"))
    assert links, "the table should have been linked"
    return [link for link in links if not (path.parent / link).resolve().exists()]


def test_a_matrix_rewritten_inside_a_group_links_from_that_group(repo: Path) -> None:
    _write_matrix(repo, _OTHER_DIAGRAM, _table("plain"))
    _write_matrix(repo, _MATRIX, _table(_ENTITY))
    moved = mcp.artifact_edit_diagram(artifact_id=_MATRIX, group="collection", dry_run=False, repo_root=str(repo))
    assert moved["wrote"], moved

    _write_matrix(repo, _MATRIX, _table(_ENTITY, _OTHER_DIAGRAM))

    grouped = repo / "diagram-catalog" / "diagrams" / "collection" / f"{_MATRIX}.md"
    assert grouped.exists()
    assert _unresolved_links(grouped) == []


def test_a_new_ungrouped_matrix_still_links_from_the_diagrams_directory(repo: Path) -> None:
    _write_matrix(repo, _OTHER_DIAGRAM, _table("plain"))
    _write_matrix(repo, _MATRIX, _table(_ENTITY, _OTHER_DIAGRAM))

    assert _unresolved_links(repo / "diagram-catalog" / "diagrams" / f"{_MATRIX}.md") == []
