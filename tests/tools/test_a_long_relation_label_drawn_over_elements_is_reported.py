"""A relation's label too long for the room its line has is drawn across elements, and the write says so.

Two elements placed one right under the other, and a three-line label on the relation between them: the
picture set the label across both. No rule reported it, so the write answered with a clean verification over
a picture nobody could read. W391 names the relation and what its label is set over.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from tests.support.patched_diagrams import entity, made, repository
from tests.support.rendered_pictures import plantuml_available

pytestmark = [
    pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found"),
    pytest.mark.usefixtures("plantuml_syntax_check"),  # the picture's rules are asked of the rendering it makes
]

_LONG = (
    "hands every accepted order over to the ledger\\nonce the customer has confirmed the basket\\n"
    "and the payment provider has answered it"
)


def _found(answer: dict[str, object]) -> list[str]:
    issues = answer["verification"]["issues"]  # type: ignore[index]
    return [str(issue["message"]) for issue in issues if issue["code"] == "W391"]


@pytest.fixture
def view(tmp_path: Path) -> tuple[Path, str, str, str, str]:
    """Order Intake serving Order Ledger on a generated view: the repository, the view, the relation, the two."""
    repo = repository(tmp_path)
    generate_static_includes(repo)
    intake = entity(repo, "application-component", "Order Intake")
    ledger = entity(repo, "application-component", "Order Ledger")
    related = mcp.artifact_add_connection(
        source_entity=intake, connection_type="archimate-serving", target_entity=ledger, dry_run=False,
        repo_root=str(repo),
    )
    diagram = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Orders", entity_ids=[intake, ledger],
        connection_inference="auto", dry_run=False, repo_root=str(repo),
    ))
    return repo, diagram, str(related["artifact_id"]), intake, ledger


def test_a_label_with_no_room_beside_its_line_is_reported_with_what_it_is_set_over(
    view: tuple[Path, str, str, str, str],
) -> None:
    repo, diagram, relation, intake, ledger = view
    labelled = mcp.artifact_edit_diagram(
        artifact_id=diagram, edge_labels={relation: _LONG}, dry_run=False, repo_root=str(repo),
    )
    assert labelled["wrote"], labelled

    placed = mcp.artifact_edit_diagram(
        artifact_id=diagram, layout={"elements": {intake: {"x": 40, "y": 40}, ledger: {"x": 40, "y": 100}}},
        dry_run=False, repo_root=str(repo),
    )

    assert placed["wrote"], placed
    [message] = _found(placed)
    assert "the label of the relation between «Order Intake» and «Order Ledger» over «Order Intake»" in message
    assert "over «Order Ledger»" in message


def test_a_short_label_with_room_is_not(view: tuple[Path, str, str, str, str]) -> None:
    repo, diagram, relation, intake, ledger = view
    mcp.artifact_edit_diagram(artifact_id=diagram, edge_labels={relation: "serves"}, dry_run=False, repo_root=str(repo))

    placed = mcp.artifact_edit_diagram(
        artifact_id=diagram, layout={"elements": {intake: {"x": 40, "y": 40}, ledger: {"x": 40, "y": 240}}},
        dry_run=False, repo_root=str(repo),
    )

    assert placed["wrote"], placed
    assert _found(placed) == []
