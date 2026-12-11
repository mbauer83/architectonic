"""A label stated for an arrow is in the picture the same write leaves (B223 #72).

`artifact_edit_diagram(edge_labels=…)` on a diagram whose body the product generates wrote the label into the
frontmatter and left the body as it was, so the stored picture went on drawing the arrow without it until a
separate `puml='auto-sync'` — which refuses to be combined with the edit. One write, one picture.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.repository.frontmatter import body_after_frontmatter, parse_frontmatter
from src.infrastructure.mcp import mcp_artifact_server as mcp


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _component(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, summary=f"{name}.", dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _view_of_one_serving(repo: Path) -> tuple[str, str]:
    """An ArchiMate view of two components and the serving between them: its id, and the relation's key."""
    source, target = _component(repo, "Order Intake"), _component(repo, "Order Ledger")
    related = mcp.artifact_add_connection(
        source_entity=source, connection_type="archimate-serving", target_entity=target, dry_run=False,
        repo_root=str(repo),
    )
    assert related["wrote"], related
    connection = str(related["artifact_id"])
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Orders", entity_ids=[source, target],
        connection_inference="auto", dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"]), connection


def _stored(repo: Path, diagram: str) -> str:
    [path] = (repo / "diagram-catalog" / "diagrams").glob(f"{diagram}*.puml")
    return path.read_text(encoding="utf-8")


def test_a_label_stated_for_an_arrow_is_drawn_by_the_same_write(repo: Path) -> None:
    diagram, relation = _view_of_one_serving(repo)
    assert "hands over orders" not in _stored(repo, diagram)

    edited = mcp.artifact_edit_diagram(
        artifact_id=diagram, edge_labels={relation: "hands over orders"}, dry_run=False, repo_root=str(repo),
    )

    assert edited["wrote"], edited
    stored = _stored(repo, diagram)
    assert "hands over orders" in str(parse_frontmatter(stored).get("edge-labels"))
    assert "hands over orders" in body_after_frontmatter(stored)


def test_a_label_changed_and_then_cleared_is_the_picture_s_each_time(repo: Path) -> None:
    diagram, relation = _view_of_one_serving(repo)
    for label in ("hands over orders", "posts each order"):
        mcp.artifact_edit_diagram(
            artifact_id=diagram, edge_labels={relation: label}, dry_run=False, repo_root=str(repo),
        )
        assert label in body_after_frontmatter(_stored(repo, diagram))
    assert "hands over orders" not in body_after_frontmatter(_stored(repo, diagram))

    mcp.artifact_edit_diagram(artifact_id=diagram, edge_labels={relation: None}, dry_run=False, repo_root=str(repo))

    assert "posts each order" not in _stored(repo, diagram)


def test_the_one_label_write_the_page_makes_draws_it_too(repo: Path) -> None:
    """`PUT /api/diagrams/{id}/edges/{key}/label` is this function: the page's write, as the tool's."""
    from src.application.artifacts.repository import ArtifactRepository  # noqa: PLC0415
    from src.application.artifacts.visibility import UNRESTRICTED  # noqa: PLC0415
    from src.application.verification.artifact_verifier import ArtifactVerifier  # noqa: PLC0415
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry  # noqa: PLC0415
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
    from src.infrastructure.write.artifact_write_ops import set_diagram_edge_label  # noqa: PLC0415

    diagram, relation = _view_of_one_serving(repo)

    written = set_diagram_edge_label(
        repo_root=repo, store=ArtifactRepository(shared_artifact_index(repo), scope=UNRESTRICTED),
        verifier=ArtifactVerifier(catalogs=build_runtime_catalogs(get_module_registry())),
        clear_repo_caches=lambda _root: None, artifact_id=diagram, edge_key=relation, label="hands over orders",
        dry_run=False,
    )

    assert written.wrote, written
    assert "hands over orders" in body_after_frontmatter(_stored(repo, diagram))
