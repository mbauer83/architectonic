"""A relation a diagram stops drawing takes the label the diagram states for it along, whichever way it leaves.

A label in `edge-labels` is keyed by the drawn relation it sits on. Removing both of a labelled relation's ends
on the canvas took the relation out of `connection-ids-used` and left its label, and the save was refused:
`E410: edge-labels key '…' names no relation this diagram draws (dangling override)`. The same held for a
relation taken off the drawing alone, and for one deleted from the model in the same save. One rule now says
which stored labels leave (`diagram_recorded_entities.labels_whose_relation_left`), asked of the reading the
verifier asks (`drawn_relation_ends`), and the one write every surface ends in applies it and says so.

A label the edit itself states for a relation the diagram does not draw is still refused: only a label the
diagram held for a relation it drew goes with that relation.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.artifact_id import stable_conn_id, stable_id
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_write
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from tests.support.api_app import build_api_app
from tests.support.patched_diagrams import entity, errors, made, repository, stored
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

LABEL = "hands over orders"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = repository(tmp_path)
    generate_static_includes(root)
    return root


def _related(repo: Path, source: str, target: str) -> str:
    return made(mcp.artifact_add_connection(
        source_entity=source, connection_type="archimate-serving", target_entity=target, dry_run=False,
        repo_root=str(repo),
    ))


@pytest.fixture
def orders(repo: Path) -> dict[str, str]:
    """Intake serves Ledger, labelled on the diagram; Archive serves Report, unlabelled. All four drawn."""
    ids = {name: entity(repo, "application-component", name) for name in ("Intake", "Ledger", "Archive", "Report")}
    ids["labelled"] = _related(repo, ids["Intake"], ids["Ledger"])
    ids["plain"] = _related(repo, ids["Archive"], ids["Report"])
    ids["diagram"] = made(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Orders",
        entity_ids=[ids[name] for name in ("Intake", "Ledger", "Archive", "Report")],
        connection_inference="auto", dry_run=False, repo_root=str(repo),
    ))
    labelled = mcp.artifact_edit_diagram(
        artifact_id=ids["diagram"], edge_labels={ids["labelled"]: LABEL}, dry_run=False, repo_root=str(repo),
    )
    assert labelled["wrote"], labelled
    assert _labels(repo, ids) == {stable_conn_id(ids["labelled"]): LABEL}
    return ids


@pytest.fixture
def client(repo: Path, orders: dict[str, str]) -> Iterator[TestClient]:
    s.init_state(ArtifactRepository(shared_artifact_index([repo]), scope=UNRESTRICTED), repo, None)
    try:
        with TestClient(build_api_app(diagrams_router)) as served:
            yield served
    finally:
        reset_state_for_test()


def _labels(repo: Path, ids: dict[str, str]) -> dict[str, str]:
    """The stored labels, by the stable form of the relation each names."""
    labels = stored(repo, ids["diagram"]).get("edge-labels") or {}
    return {stable_conn_id(key): label for key, label in labels.items()}


def _canvas_save(client: TestClient, ids: dict[str, str], **stated: Any) -> dict[str, Any]:
    """The replacement the canvas's save sends (`useDiagramSave.writeMembership`): the composition as the session
    left it, the revision it read, and a layout patch, with what *stated* changes."""
    detail = client.get(f"/api/diagrams/{ids['diagram']}").json()
    return {
        "diagram_type": detail["diagram_type"], "name": detail["name"],
        "entity_ids": detail["entity_ids_used"], "connection_ids": detail["connection_ids_used"],
        "base_revision": detail["revision"], "layout_patch": {}, "dry_run": False, **stated,
    }


def _saved(client: TestClient, ids: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    answered = client.put(f"/api/diagrams/{ids['diagram']}", json=body)
    assert answered.status_code == 200, answered.text
    written = answered.json()
    assert written["wrote"], errors(written)
    return written


def _without(listed: list[str], *gone: str) -> list[str]:
    def stable(one: str) -> str:
        return stable_conn_id(one) if "---" in one else stable_id(one)

    left = {stable(one) for one in gone}
    return [one for one in listed if stable(one) not in left]


def test_removing_both_ends_on_the_canvas_saves_and_takes_the_label(
    repo: Path, orders: dict[str, str], client: TestClient,
) -> None:
    """The owner's save: both ends of the labelled relation removed, and another relation's details edited in
    the same save. Before, 400: `E410: edge-labels key '…' names no relation this diagram draws`."""
    body = _canvas_save(client, orders, commands=[
        {"op": "model.relation.edit", "artifact_id": orders["plain"], "description": "Archive feeds the report."},
    ])
    body["entity_ids"] = _without(body["entity_ids"], orders["Intake"], orders["Ledger"])
    body["connection_ids"] = _without(body["connection_ids"], orders["labelled"])

    written = _saved(client, orders, body)

    assert _labels(repo, orders) == {}
    said = " ".join(written["warnings"])
    assert f"took its label '{LABEL}' with it" in said
    after = stored(repo, orders["diagram"])
    assert [stable_conn_id(one) for one in after["connection-ids-used"]] == [stable_conn_id(orders["plain"])]
    assert {stable_id(one) for one in after["entity-ids-used"]} == {
        stable_id(orders[name]) for name in ("Archive", "Report")}


def test_taking_the_line_alone_off_the_canvas_takes_its_label(
    repo: Path, orders: dict[str, str], client: TestClient,
) -> None:
    body = _canvas_save(client, orders)
    body["connection_ids"] = _without(body["connection_ids"], orders["labelled"])

    _saved(client, orders, body)

    assert _labels(repo, orders) == {}


def test_deleting_the_relation_from_the_model_in_the_save_takes_its_label(
    repo: Path, orders: dict[str, str], client: TestClient,
) -> None:
    body = _canvas_save(client, orders, commands=[{"op": "model.relation.delete", "artifact_id": orders["labelled"]}])
    body["connection_ids"] = _without(body["connection_ids"], orders["labelled"])

    _saved(client, orders, body)

    assert _labels(repo, orders) == {}


def test_a_restated_member_list_takes_the_label(repo: Path, orders: dict[str, str]) -> None:
    answer = mcp.artifact_edit_diagram(
        artifact_id=orders["diagram"], entity_ids=[orders["Archive"], orders["Report"]], dry_run=False,
        repo_root=str(repo),
    )

    assert answer["wrote"], answer
    assert not errors(answer)
    assert _labels(repo, orders) == {}
    assert f"took its label '{LABEL}' with it" in " ".join(answer["warnings"])


def test_a_restated_relation_list_takes_the_label(repo: Path, orders: dict[str, str]) -> None:
    answer = mcp.artifact_edit_diagram(
        artifact_id=orders["diagram"], connection_ids=[orders["plain"]], dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"], answer
    assert _labels(repo, orders) == {}


def test_a_batch_membership_edit_takes_the_label(repo: Path, orders: dict[str, str]) -> None:
    answer = artifact_bulk_write(
        items=[{"op": "edit_diagram", "artifact_id": orders["diagram"],
                "entity_ids_used": [orders["Archive"], orders["Report"]]}],
        dry_run=False, repo_root=str(repo), detail="full",
    )

    assert answer["committed"], answer
    assert _labels(repo, orders) == {}


def test_a_relation_deleted_from_the_model_leaves_every_diagram_with_its_label(
    repo: Path, orders: dict[str, str],
) -> None:
    answer = mcp.artifact_edit_connection(
        source_entity=orders["Intake"], target_entity=orders["Ledger"], connection_type="archimate-serving",
        operation="remove", dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"], answer
    assert _labels(repo, orders) == {}


def test_a_retyped_relation_keeps_its_label_under_its_new_key(repo: Path, orders: dict[str, str]) -> None:
    """A retype respells the relation in every diagram that draws it; its label moves to the new key."""
    from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeWriter  # noqa: PLC0415

    FilesystemRepoUpgradeWriter(repo).retype_connection(
        orders["Intake"], orders["Ledger"], "archimate-serving", "archimate-flow")

    retyped = stable_conn_id(orders["labelled"]).replace("@@archimate-serving", "@@archimate-flow")
    assert _labels(repo, orders) == {retyped: LABEL}


def test_a_member_kept_keeps_the_label_of_its_relation(repo: Path, orders: dict[str, str]) -> None:
    answer = mcp.artifact_edit_diagram(
        artifact_id=orders["diagram"], entity_ids=[orders[name] for name in ("Intake", "Ledger", "Archive")],
        dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"], answer
    assert _labels(repo, orders) == {stable_conn_id(orders["labelled"]): LABEL}


def test_a_label_stated_for_a_relation_not_drawn_is_still_refused(repo: Path, orders: dict[str, str]) -> None:
    """Only a label the diagram held for a relation it drew leaves with it; one the edit states is the caller's."""
    answer = mcp.artifact_edit_diagram(
        artifact_id=orders["diagram"], connection_ids=[orders["plain"]],
        edge_labels={orders["labelled"]: "posts each order"}, dry_run=False, repo_root=str(repo),
    )

    assert answer["wrote"] is False, answer
    assert any(issue["code"] == "E410" for issue in errors(answer)), answer


class TestTheRule:
    """`labels_whose_relation_left` over statements the test owns."""

    RELATION = "APP@1.aaaaaaa---APP@1.bbbbbbb@@archimate-serving"
    OTHER = "APP@1.ccccccc---APP@1.ddddddd@@archimate-serving"
    STORED: dict[str, object] = {"connection-ids-used": [RELATION, OTHER]}

    def kept(self, labels: dict[str, str], drawn: list[str], stated: dict[str, str | None] | None = None,
             stored: dict[str, object] | None = None) -> tuple[dict[str, str] | None, list[str]]:
        from src.infrastructure.write.artifact_write.diagram_recorded_entities import (  # noqa: PLC0415
            labels_whose_relation_left,
        )

        said: list[str] = []
        kept = labels_whose_relation_left(
            labels, stored=self.STORED if stored is None else stored,
            written={"connection-ids-used": drawn}, stated=stated, warnings=said,
        )
        return kept, said

    def test_a_label_whose_relation_left_goes_and_is_said(self) -> None:
        kept, said = self.kept({self.RELATION: "feeds", self.OTHER: "reads"}, [self.OTHER])

        assert kept == {self.OTHER: "reads"}
        assert said == [f"relation {self.RELATION} is no longer drawn and took its label 'feeds' with it"]

    def test_the_last_label_going_leaves_none(self) -> None:
        assert self.kept({self.RELATION: "feeds"}, [self.OTHER])[0] is None

    def test_a_label_under_another_spelling_of_the_relation_goes_too(self) -> None:
        slugged = "APP@1.aaaaaaa.intake---APP@1.bbbbbbb.ledger@@archimate-serving"
        assert self.kept({slugged: "feeds"}, [self.OTHER])[0] is None

    def test_a_label_the_write_states_is_kept_for_verification(self) -> None:
        kept, said = self.kept({self.RELATION: "feeds"}, [self.OTHER], stated={self.RELATION: "feeds"})

        assert kept == {self.RELATION: "feeds"}
        assert not said

    def test_a_label_the_stored_diagram_did_not_draw_either_is_not_the_write_s_to_drop(self) -> None:
        kept, _ = self.kept({self.RELATION: "feeds"}, [self.OTHER], stored={"connection-ids-used": [self.OTHER]})

        assert kept == {self.RELATION: "feeds"}

    def test_a_malformed_key_is_kept_for_verification(self) -> None:
        assert self.kept({"Intake->Ledger": "feeds"}, [self.OTHER])[0] == {"Intake->Ledger": "feeds"}
