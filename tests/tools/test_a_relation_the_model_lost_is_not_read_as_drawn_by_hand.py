"""A relation the model has deleted, still drawn by the body that recorded it, is stale and not the hand's.

A batch removed relations a generated diagram drew and was not asked to reconcile it. The next edit of the
diagram's member list was refused: "has a picture drawn by hand: it draws what a generated picture would not:
relations A → B". Nobody had drawn anything by hand. Only a reconcile left what the model had lost out of the
ownership question; every other write that asks it now reads the same off the diagram (`lost_by_the_model`).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.diagram_body_ownership import BodyWrittenByHand
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk.write import artifact_bulk_write
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from tests.support.patched_diagrams import entity, errors, made, repository, stored, stored_text
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_SERVING = "archimate-serving"


@pytest.fixture
def view(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A, B and C, each serving the next and A serving C, on a diagram generated from them."""
    repo = repository(tmp_path)
    generate_static_includes(repo)
    ids = {name: entity(repo, "application-component", name) for name in ("A", "B", "C")}
    for source, target in (("A", "B"), ("B", "C"), ("A", "C")):
        added = mcp.artifact_add_connection(
            source_entity=ids[source], connection_type=_SERVING, target_entity=ids[target], dry_run=False,
            repo_root=str(repo),
        )
        assert added["wrote"], added
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Serving", entity_ids=[ids["A"], ids["B"], ids["C"]],
        dry_run=False, repo_root=str(repo),
    ))
    return repo, ids


def _removed_in_a_batch(repo: Path, ids: dict[str, str], *, auto_sync_diagrams: bool) -> None:
    answer = artifact_bulk_write(
        items=[{"op": "edit_connection", "operation": "remove", "source_entity": ids["A"],
                "connection_type": _SERVING, "target_entity": ids["B"]}],
        dry_run=False, auto_sync_diagrams=auto_sync_diagrams, repo_root=str(repo),
    )
    assert answer["committed"] is True, answer


def _relations_recorded(repo: Path, ids: dict[str, str]) -> int:
    return len(stored(repo, ids["diagram"]).get("connection-ids-used") or [])


def _arrows_drawn(repo: Path, ids: dict[str, str]) -> int:
    body = stored_text(repo, ids["diagram"]).splitlines()
    return sum(1 for line in body if line.startswith("APP_") and "-->" in line)


def test_a_member_list_is_restated_over_a_diagram_drawing_a_relation_the_model_lost(
    view: tuple[Path, dict[str, str]],
) -> None:
    repo, ids = view
    _removed_in_a_batch(repo, ids, auto_sync_diagrams=False)
    assert (_relations_recorded(repo, ids), _arrows_drawn(repo, ids)) == (3, 3), "the diagram is stale"

    answer = mcp.artifact_edit_diagram(
        artifact_id=ids["diagram"], entity_ids=[ids["A"], ids["B"], ids["C"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert not errors(answer)
    assert (_relations_recorded(repo, ids), _arrows_drawn(repo, ids)) == (2, 2)


def test_a_picture_that_is_drawn_by_hand_is_still_kept(view: tuple[Path, dict[str, str]]) -> None:
    repo, ids = view
    by_hand = stored_text(repo, ids["diagram"]).split("---\n", 2)[2].replace(
        "@enduml", 'rectangle "Drawn by hand" as by_hand\n@enduml')
    drawn = mcp.artifact_edit_diagram(artifact_id=ids["diagram"], puml=by_hand, dry_run=False, repo_root=str(repo))
    assert drawn["wrote"] is True, drawn
    _removed_in_a_batch(repo, ids, auto_sync_diagrams=False)

    with pytest.raises(BodyWrittenByHand) as refused:
        mcp.artifact_edit_diagram(
            artifact_id=ids["diagram"], entity_ids=[ids["A"], ids["B"]], dry_run=False, repo_root=str(repo),
        )

    assert "Drawn by hand" in str(refused.value)
    assert "A → B" not in str(refused.value), "the relation the model lost is not named as the hand's"


def test_a_batch_asked_to_reconcile_the_diagrams_it_touches_redraws_this_one(
    view: tuple[Path, dict[str, str]],
) -> None:
    repo, ids = view

    _removed_in_a_batch(repo, ids, auto_sync_diagrams=True)

    assert (_relations_recorded(repo, ids), _arrows_drawn(repo, ids)) == (2, 2)
