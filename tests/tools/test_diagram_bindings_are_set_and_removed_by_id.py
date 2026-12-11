"""A patch sets a binding under its id and removes one by its id, and leaves the diagram's elements alone.

Replacing a binding was detach, then add: two writes, the first leaving the element unbound. In a patch a
binding stated under a stored id takes that binding's place, one under a new id is added, and one named in
`remove_binding_ids` goes — with the entity only it recorded, where the diagram's record follows its bindings.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.diagram_patch import DiagramPatchRefused
from src.infrastructure.mcp.artifact_mcp.patch_tools import artifact_patch_diagram
from tests.support.patched_diagrams import entity, repository, sequence, stored, stored_text
from tests.support.rendered_pictures import plantuml_available

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

_MESSAGES = 6


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return repository(tmp_path)


def test_a_binding_set_under_its_id_replaces_the_stored_one(repo: Path) -> None:
    diagram, ledger = sequence(repo, messages=_MESSAGES), entity(repo, "application-component", "Ledger")
    (binding,) = stored(repo, diagram)["bindings"]
    elements = stored(repo, diagram)["diagram-entities"]

    answer = artifact_patch_diagram(
        artifact_id=diagram, set_bindings=[{**binding, "target": {"entity_id": ledger}}], dry_run=False,
        repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    after = stored(repo, diagram)
    assert [one["target"]["entity_id"] for one in after["bindings"]] == [ledger]
    assert after["entity-ids-used"] == [ledger] and after["diagram-entities"] == elements


def test_a_binding_is_removed_by_its_id_with_the_entity_it_recorded(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    (binding,) = stored(repo, diagram)["bindings"]

    answer = artifact_patch_diagram(
        artifact_id=diagram, remove_binding_ids=[binding["id"]], dry_run=False, repo_root=str(repo))

    assert answer["wrote"] is True, answer
    after = stored(repo, diagram)
    assert not after.get("bindings") and not after.get("entity-ids-used")
    assert len(after["diagram-entities"]["message"]) == _MESSAGES


def test_one_binding_goes_and_another_comes_in_one_write(repo: Path) -> None:
    diagram, ledger = sequence(repo, messages=_MESSAGES), entity(repo, "application-component", "Ledger")
    (binding,) = stored(repo, diagram)["bindings"]
    second = {"id": "bind-l1", "subject": {"kind": "entity", "id": "l1"}, "correspondence_kind": "represents",
              "target": {"entity_id": ledger}}

    answer = artifact_patch_diagram(
        artifact_id=diagram, remove_binding_ids=[binding["id"]], set_bindings=[second], dry_run=False,
        repo_root=str(repo),
    )

    assert answer["wrote"] is True, answer
    after = stored(repo, diagram)
    assert [one["id"] for one in after["bindings"]] == ["bind-l1"] and after["entity-ids-used"] == [ledger]


def test_a_binding_the_diagram_does_not_hold_is_refused_by_its_id(repo: Path) -> None:
    diagram = sequence(repo, messages=_MESSAGES)
    before = stored_text(repo, diagram)

    with pytest.raises(DiagramPatchRefused, match="bind-nothing"):
        artifact_patch_diagram(artifact_id=diagram, remove_binding_ids=["bind-nothing"], dry_run=False,
                               repo_root=str(repo))

    assert stored_text(repo, diagram) == before
