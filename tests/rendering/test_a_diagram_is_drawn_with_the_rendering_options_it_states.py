"""A diagram states its rendering options once, and every body drawn for it is drawn with them (B29).

The options are declared by the diagram type and served beside its structure; a diagram stores the values it
chooses under `rendering-options`, and a create, an edit and a refresh all draw with them. Before the port
an ArchiMate view's `direction` was accepted by `artifact_create_diagram` and never applied (B131), and a C4
diagram's `show_node_descriptions` was documented per diagram and read only from the type's config (B92).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp._diagram_scaffold import build_diagram_scaffold

_GLYPH = "<$archimate_"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-OPT" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _entity(repo: Path, artifact_type: str, name: str) -> str:
    result = mcp.artifact_create_entity(
        artifact_type=artifact_type, name=name, summary=f"Summary for {name}", dry_run=False, repo_root=str(repo),
    )
    assert result["wrote"], result
    return str(result["artifact_id"])


def _parts(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    return parse_yaml(reading.text), text.split("---", 2)[2]


def _goals(repo: Path) -> list[str]:
    return [_entity(repo, "goal", "A goal"), _entity(repo, "goal", "Another goal")]


def _created(repo: Path, **arguments: object) -> dict:
    created = mcp.artifact_create_diagram(
        diagram_type="archimate-motivation", name="Options", dry_run=False, repo_root=str(repo), **arguments,
    )
    assert created["wrote"], created
    return created


def test_a_new_view_is_stored_and_drawn_with_the_options_it_states(repo: Path) -> None:
    created = _created(
        repo, entity_ids=_goals(repo), rendering_options={"direction": "left_to_right", "type_markers": "labels"},
    )

    fm, body = _parts(repo / str(created["path"]))

    assert fm["rendering-options"] == {"direction": "left_to_right", "type_markers": "labels"}
    assert "left to right direction" in body and "top to bottom direction" not in body
    assert _GLYPH not in body


def test_a_view_stating_nothing_is_drawn_as_before_and_stores_nothing(repo: Path) -> None:
    created = _created(repo, entity_ids=_goals(repo), rendering_options={"direction": "top_to_bottom"})

    fm, body = _parts(repo / str(created["path"]))

    assert "rendering-options" not in fm
    assert "top to bottom direction" in body and _GLYPH in body


def test_an_edit_of_the_options_alone_redraws_the_body_and_a_refresh_keeps_them(repo: Path) -> None:
    created = _created(repo, entity_ids=_goals(repo))

    edited = mcp.artifact_edit_diagram(
        artifact_id=str(created["artifact_id"]), rendering_options={"direction": "left_to_right"}, dry_run=False,
        repo_root=str(repo),
    )
    assert edited["wrote"], edited
    _fm, body = _parts(repo / str(edited["path"]))
    assert "left to right direction" in body

    synced = mcp.artifact_edit_diagram(
        artifact_id=str(created["artifact_id"]), puml="auto-sync", dry_run=False, repo_root=str(repo),
    )
    fm, body = _parts(repo / str(edited["path"]))
    assert synced.get("wrote", True), synced
    assert fm["rendering-options"] == {"direction": "left_to_right"}
    assert "left to right direction" in body


def test_an_option_or_value_the_type_does_not_offer_is_refused(repo: Path) -> None:
    goals = _goals(repo)
    for stated in ({"shape": "official"}, {"direction": "diagonal"}):
        with pytest.raises(ValueError, match="rendering option"):
            mcp.artifact_create_diagram(
                diagram_type="archimate-motivation", name="Refused", entity_ids=goals, rendering_options=stated,
                dry_run=False, repo_root=str(repo),
            )


def test_a_stored_option_the_type_does_not_offer_is_reported(repo: Path) -> None:
    created = _created(repo, entity_ids=_goals(repo))
    path = repo / str(created["path"])
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("diagram-type: archimate-motivation\n",
                                 "diagram-type: archimate-motivation\nrendering-options:\n  shape: official\n", 1),
                    encoding="utf-8")

    verifier = ArtifactVerifier(
        ArtifactRegistry(shared_artifact_index([repo])), catalogs=build_runtime_catalogs(get_module_registry()),
    )
    result = verifier.verify_diagram_file(path)

    assert [issue.code for issue in result.issues if issue.code == "E374"] == ["E374"]


def test_a_c4_view_is_drawn_with_its_direction_and_its_descriptions(repo: Path) -> None:
    def created_with(**arguments: object) -> tuple[dict, str]:
        created = mcp.artifact_create_diagram(
            diagram_type="c4-component", name=f"Components {len(arguments)}",
            diagram_entities={
                "container": [{"id": "api", "name": "API"}],
                "component": [{"id": "reader", "name": "Reader", "description": "Reads things", "container": "api"}],
            },
            dry_run=False, repo_root=str(repo), **arguments,
        )
        assert created["wrote"], created
        return _parts(repo / str(created["path"]))

    fm, body = created_with(rendering_options={"direction": "top_to_bottom", "node_descriptions": "shown"})
    default_fm, default_body = created_with()

    assert fm["rendering-options"] == {"direction": "top_to_bottom", "node_descriptions": "shown"}
    assert "top to bottom direction" in body and "Reads things" in body
    assert "rendering-options" not in default_fm
    assert "left to right direction" in default_body and "Reads things" not in default_body


def test_the_scaffold_draws_the_direction_it_is_asked_for_on_a_view_of_several_layers(repo: Path) -> None:
    ids = [_entity(repo, "goal", "A goal"), _entity(repo, "application-component", "A component")]

    scaffold = build_diagram_scaffold(
        entity_ids=ids, diagram_name="Scaffold", direction="left_to_right", repo_root=str(repo),
        repo_scope="engagement",
    )

    assert "left to right direction" in str(scaffold["puml"])


class TestABatchEditDrawsAsTheSingleEditDoes:
    """`artifact_bulk_write`'s `edit_diagram` and `artifact_edit_diagram` draw an edit through one function
    (`drawn_for_edit`). The batch used to write the stated fields only: the options were stored and the body
    kept its old direction, and a changed member list left the old members drawn."""

    def _batch_edit(self, repo: Path, artifact_id: str, **fields: object) -> dict:
        from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_write

        answer = artifact_bulk_write(
            items=[{"op": "edit_diagram", "artifact_id": artifact_id, **fields}], dry_run=False,
            repo_root=str(repo), detail="full",
        )
        assert answer["committed"], answer
        return answer

    def test_the_options_alone_redraw_a_generated_body(self, repo: Path) -> None:
        created = _created(repo, entity_ids=_goals(repo))

        self._batch_edit(repo, str(created["artifact_id"]), rendering_options={"direction": "left_to_right"})

        fm, body = _parts(repo / str(created["path"]))
        assert fm["rendering-options"] == {"direction": "left_to_right"}
        assert "left to right direction" in body and "top to bottom direction" not in body

    def test_a_stated_member_list_redraws_the_body_without_the_member_that_left(self, repo: Path) -> None:
        kept, dropped = _goals(repo)
        created = _created(repo, entity_ids=[kept, dropped])

        self._batch_edit(repo, str(created["artifact_id"]), entity_ids_used=[kept])

        fm, body = _parts(repo / str(created["path"]))
        assert fm["entity-ids-used"] == [kept]
        assert "Another goal" not in body and "A goal" in body

    def test_the_batch_and_the_single_edit_draw_the_same_body(self, repo: Path) -> None:
        goals = _goals(repo)
        by_batch = _created(repo, entity_ids=goals)
        by_tool = mcp.artifact_create_diagram(
            diagram_type="archimate-motivation", name="Options too", dry_run=False, repo_root=str(repo),
            entity_ids=goals,
        )
        assert by_tool["wrote"], by_tool

        self._batch_edit(repo, str(by_batch["artifact_id"]), rendering_options={"direction": "left_to_right"})
        edited = mcp.artifact_edit_diagram(
            artifact_id=str(by_tool["artifact_id"]), rendering_options={"direction": "left_to_right"},
            dry_run=False, repo_root=str(repo),
        )
        assert edited["wrote"], edited

        # The two differ only by their names, which the body states.
        drawn_by_tool = (
            _parts(repo / str(edited["path"]))[1].replace("options-too", "options").replace("Options too", "Options")
        )
        assert _parts(repo / str(by_batch["path"]))[1] == drawn_by_tool
