"""A binding stated again under its id is the stored binding changed, not a second one beside it.

`artifact_edit_diagram(bindings=…)` appended what it was given to what the diagram stored. Sending back a
binding as it was read then named one subject and one target twice, and the write was refused as a duplicate
(E404, E408) — so the bindings could not be resent with the elements they belong to, and changing one meant
detaching it first.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.patched_diagrams import entity, repository, sequence, stored
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


def test_a_binding_sent_back_as_read_is_written_once(repo: Path) -> None:
    diagram = sequence(repo, messages=2)
    (binding,) = stored(repo, diagram)["bindings"]

    answer = mcp.artifact_edit_diagram(artifact_id=diagram, bindings=[binding], dry_run=False, repo_root=str(repo))

    assert answer["wrote"] is True, answer
    assert stored(repo, diagram)["bindings"] == [binding]


def test_a_binding_restated_with_another_target_replaces_the_stored_one(repo: Path) -> None:
    diagram, ledger = sequence(repo, messages=2), entity(repo, "application-component", "Ledger")
    (binding,) = stored(repo, diagram)["bindings"]

    answer = mcp.artifact_edit_diagram(
        artifact_id=diagram, bindings=[{**binding, "target": {"entity_id": ledger}}], dry_run=False,
        repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    assert [one["target"]["entity_id"] for one in stored(repo, diagram)["bindings"]] == [ledger]


def test_a_binding_under_a_new_id_is_added_beside_the_stored_ones(repo: Path) -> None:
    diagram, ledger = sequence(repo, messages=2), entity(repo, "application-component", "Ledger")
    (binding,) = stored(repo, diagram)["bindings"]
    second = {"id": "bind-l1", "subject": {"kind": "entity", "id": "l1"}, "correspondence_kind": "represents",
              "target": {"entity_id": ledger}}

    answer = mcp.artifact_edit_diagram(artifact_id=diagram, bindings=[second], dry_run=False, repo_root=str(repo))

    assert answer["wrote"] is True, answer
    assert [one["id"] for one in stored(repo, diagram)["bindings"]] == [binding["id"], "bind-l1"]
