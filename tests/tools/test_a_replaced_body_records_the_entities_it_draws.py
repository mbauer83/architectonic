"""A write that replaces a diagram's body takes off the record what the new body no longer draws.

`entity-ids-used` is a claim about the picture exactly as `connection-ids-used` is. Connections were
reconciled against a new body; entities were merged into the stored list and never removed, so a body
that stopped drawing an entity left it recorded — with the grouping that held it and the connections
that reached it — and the write was refused for recording what the picture does not draw (E309) unless
the caller restated the whole list.

Held as a round trip: what the write records, verification accepts, by the one judgement both apply.
Stated over both ways a body arrives — supplied as PUML, or drawn again from the diagram's own elements
by a sync — and with the negative that keeps a caller's statement a statement.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.workspace.engagement_repo_template import ensure_arch_repo_defaults


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    ensure_arch_repo_defaults(root)
    return root


def _entity(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, summary=f"Summary for {name}",
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _connect(repo: Path, source: str, target: str) -> str:
    made = mcp.artifact_add_connection(
        source_entity=source, target_entity=target, connection_type="archimate-serving",
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _alias(entity_id: str) -> str:
    return f"APP_{entity_id.split('.')[1]}"


def _stored(path: Path) -> dict:
    return parse_frontmatter(path.read_text(encoding="utf-8"))


def _errors(path: Path, repo: Path) -> list[str]:
    verified = asyncio.run(mcp.artifact_verify(str(path), repo_root=str(repo), repo_scope="engagement"))
    return [issue["code"] for issue in verified["issues"] if issue["severity"] == "error"]


@pytest.fixture()
def three_drawn(repo: Path) -> tuple[Path, str, str, str, str, str, str]:
    """A diagram of three elements in a chain, the last of them in a box of its own."""
    first, second, third = _entity(repo, "Order Service"), _entity(repo, "Order Store"), _entity(repo, "Archive")
    kept, reaching_third = _connect(repo, first, second), _connect(repo, second, third)
    created = mcp.artifact_create_diagram(
        name="Chain", diagram_type="archimate-application", entity_ids=[first, second, third],
        authored_groupings=[
            {"label": "Cold Storage", "entity-ids": [third]},
            {"label": "Serving", "entity-ids": [first, third]},
        ],
        dry_run=False, repo_root=str(repo),
    )
    assert created["wrote"], created
    path = repo / str(created["path"])
    assert sorted(_stored(path)["entity-ids-used"]) == sorted([first, second, third])
    assert sorted(_stored(path)["connection-ids-used"]) == sorted([kept, reaching_third])
    return path, str(created["artifact_id"]), first, second, third, kept, reaching_third


def _body_of_the_first_two(first: str, second: str) -> str:
    return (
        "@startuml chain\n"
        f'rectangle "Order Service" <<application_component>> as {_alias(first)}\n'
        f'rectangle "Order Store" <<application_component>> as {_alias(second)}\n'
        f"{_alias(first)} --> {_alias(second)}\n"
        "@enduml"
    )


class TestABodySuppliedAsPuml:
    def test_what_the_new_body_dropped_leaves_the_record_and_the_answer_names_it(
        self, repo: Path, three_drawn: tuple[Path, str, str, str, str, str, str]
    ) -> None:
        path, diagram_id, first, second, third, kept, reaching_third = three_drawn

        answer = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml=_body_of_the_first_two(first, second), dry_run=False, repo_root=str(repo),
        )

        assert answer["wrote"], answer["verification"]
        stored = _stored(path)
        assert sorted(stored["entity-ids-used"]) == sorted([first, second])
        assert stored["connection-ids-used"] == [kept], "a connection only the dropped entity kept goes with it"
        assert stored["authored-groupings"] == [
            {key: value for key, value in box.items() if key != "entity-ids"} | {"entity-ids": [first]}
            for box in stored["authored-groupings"]
        ], "the box that held only the dropped entity is gone, and the other keeps its other member"
        assert [box["label"] for box in stored["authored-groupings"]] == ["Serving"]
        assert answer["removed_entity_ids"] == [third]
        assert answer["removed_connection_ids"] == [reaching_third]
        assert any(third in warning for warning in answer["warnings"])
        assert any("Cold Storage" in warning for warning in answer["warnings"])

    def test_round_trip_what_the_write_records_verification_accepts(
        self, repo: Path, three_drawn: tuple[Path, str, str, str, str, str, str]
    ) -> None:
        path, diagram_id, first, second, *_ = three_drawn

        assert mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml=_body_of_the_first_two(first, second), dry_run=False, repo_root=str(repo),
        )["wrote"]

        assert _errors(path, repo) == []

    def test_a_dry_run_names_the_same_removals_and_writes_nothing(
        self, repo: Path, three_drawn: tuple[Path, str, str, str, str, str, str]
    ) -> None:
        path, diagram_id, first, second, third, _, reaching_third = three_drawn
        before = path.read_text(encoding="utf-8")

        answer = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml=_body_of_the_first_two(first, second), dry_run=True, repo_root=str(repo),
        )

        assert answer["removed_entity_ids"] == [third] and answer["removed_connection_ids"] == [reaching_third]
        assert path.read_text(encoding="utf-8") == before

    def test_a_caller_who_states_the_entity_list_is_taken_at_their_word(
        self, repo: Path, three_drawn: tuple[Path, str, str, str, str, str, str]
    ) -> None:
        """The list is a statement, so nothing is taken off it — and recording an entity the body does
        not draw is then refused, as it was."""
        path, diagram_id, first, second, third, *_ = three_drawn
        before = path.read_text(encoding="utf-8")

        answer = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml=_body_of_the_first_two(first, second),
            entity_ids=[first, second, third], dry_run=False, repo_root=str(repo),
        )

        assert not answer["wrote"]
        assert "E309" in [issue["code"] for issue in answer["verification"]["issues"]]
        assert "removed_entity_ids" not in answer
        assert path.read_text(encoding="utf-8") == before

    def test_a_body_that_still_draws_everything_removes_nothing(
        self, repo: Path, three_drawn: tuple[Path, str, str, str, str, str, str]
    ) -> None:
        path, diagram_id, first, second, third, *_ = three_drawn
        body = _body_of_the_first_two(first, second).replace(
            "@enduml",
            f'rectangle "Archive" <<application_component>> as {_alias(third)}\n'
            f"{_alias(second)} --> {_alias(third)}\n@enduml",
        )

        answer = mcp.artifact_edit_diagram(artifact_id=diagram_id, puml=body, dry_run=False, repo_root=str(repo))

        assert answer["wrote"], answer["verification"]
        assert "removed_entity_ids" not in answer
        assert sorted(_stored(path)["entity-ids-used"]) == sorted([first, second, third])


@pytest.fixture()
def activity_recording_a_bystander(repo: Path) -> tuple[Path, str, str, str]:
    """An activity diagram with one bound lane, and an entity on its record that nothing binds."""
    handler, bystander = _entity(repo, "Request Handler"), _entity(repo, "Bystander")
    made = mcp.artifact_create_diagram(
        diagram_type="activity", name="Handle a Request",
        diagram_entities={
            "swimlane": [{"id": "ln1", "label": "Handler", "binding": {"target": {"entity_id": handler}}}],
            "action": [{"id": "a1", "label": "Receive"}],
        },
        diagram_connections=[{"id": "c1", "conn_type": "step-in-lane", "source": "a1", "target": "ln1"}],
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made["verification"]
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{made['artifact_id']}.puml"))
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("entity-ids-used:\n", f"entity-ids-used:\n- {bystander}\n", 1), encoding="utf-8")
    assert _errors(path, repo) == ["E309"], "the fixture is the refused state"
    return path, str(made["artifact_id"]), handler, bystander


class TestABodyDrawnAgainFromTheDiagramsOwnElements:
    def test_a_sync_records_what_it_draws_and_binds_and_names_what_left(
        self, repo: Path, activity_recording_a_bystander: tuple[Path, str, str, str]
    ) -> None:
        path, diagram_id, handler, bystander = activity_recording_a_bystander

        answer = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, puml="auto-sync", dry_run=False, repo_root=str(repo),
        )

        assert answer["wrote"], answer["verification"]
        assert _stored(path)["entity-ids-used"] == [handler], "the bound entity stays; the unbound one leaves"
        assert answer["removed_entity_ids"] == [bystander]
        assert _errors(path, repo) == []

    def test_the_sync_route_answers_the_same(
        self, repo: Path, activity_recording_a_bystander: tuple[Path, str, str, str]
    ) -> None:
        from starlette.testclient import TestClient

        from src.infrastructure.rest.routers import state as gui_state
        from src.infrastructure.rest.routers.diagrams._write import router as diagram_write_router
        from tests.support.api_app import build_api_app

        path, diagram_id, handler, bystander = activity_recording_a_bystander
        gui_state.init_state(ArtifactRepository(shared_artifact_index(repo), scope=UNRESTRICTED), repo, None)

        response = TestClient(build_api_app(diagram_write_router)).post(
            f"/api/diagrams/{diagram_id}/sync", json={"dry_run": False},
        )

        assert response.status_code == 200, response.text
        assert response.json()["removed_entity_ids"] == [bystander]
        assert _stored(path)["entity-ids-used"] == [handler]

    def test_an_edit_that_restates_the_elements_does_the_same(
        self, repo: Path, activity_recording_a_bystander: tuple[Path, str, str, str]
    ) -> None:
        path, diagram_id, handler, bystander = activity_recording_a_bystander

        answer = mcp.artifact_edit_diagram(
            artifact_id=diagram_id, name="Handle One Request", dry_run=False, repo_root=str(repo),
        )

        assert answer["wrote"], answer["verification"]
        assert _stored(path)["entity-ids-used"] == [handler]
        assert answer["removed_entity_ids"] == [bystander]
