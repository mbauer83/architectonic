"""B201 — deleting a relation from the model takes it out of every diagram that draws it, in the same write.

A removal used to leave each diagram that drew the relation recording one the model no longer held
(E302, E317) and said nothing of it on MCP. Now the write reconciles every diagram that draws it, answers
those it redrew, and a dry run names them without writing. The elements stay drawn. A hand-laid diagram,
whose body a re-sync keeps, refuses the deletion and is named; nothing is written.

Held on a copy of the self-model over MCP (REST: `test_deleting_a_relation_over_rest`), with each subject
chosen by its shape — never by name — and after every write the repository is held to the authoring
flow's invariants: no verifier error and no diagram disagreeing with its body that was not there before.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.domain.artifact_id import stable_id
from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.authoring_flows import Flow, tree_digest
from tests.support.drawn_relations import drawn_by, hand_laid, recorded_entities, relation_drawn


@pytest.fixture
def flow(self_model: Path) -> Flow:
    return Flow.over(self_model)


def _remove(flow: Flow, connection: Any, *, dry_run: bool) -> dict[str, Any]:
    return mcp.artifact_edit_connection(
        source_entity=connection.source, target_entity=connection.target, connection_type=connection.conn_type,
        operation="remove", dry_run=dry_run, repo_root=flow.root,
    )


class TestOverMcp:
    def test_a_dry_run_names_the_diagrams_and_writes_nothing(self, flow: Flow) -> None:
        relation = relation_drawn(flow.store(), by_hand_laid=False)
        drawing = {d.artifact_id for d in drawn_by(flow.store(), relation)}
        before = tree_digest(flow.repo)

        previewed = _remove(flow, relation, dry_run=True)

        assert previewed["wrote"] is False
        assert {d["artifact_id"] for d in previewed["redrawn_diagrams"]} == drawing
        assert tree_digest(flow.repo) == before

    def test_the_relation_leaves_every_drawing_and_the_elements_stay(self, flow: Flow) -> None:
        store = flow.store()
        relation = relation_drawn(store, by_hand_laid=False)
        drawing = drawn_by(store, relation)
        ends = {stable_id(relation.source), stable_id(relation.target)}
        recorded_before = {d.artifact_id: recorded_entities(d) & ends for d in drawing}

        removed = flow.step(f"removing {relation.artifact_id}", lambda: _remove(flow, relation, dry_run=False))

        assert removed["wrote"], removed
        assert {d["artifact_id"] for d in removed["redrawn_diagrams"]} == set(recorded_before)
        assert flow.store().diagrams_referencing_artifact(relation.artifact_id) == []
        for diagram in flow.store().list_diagrams():
            if diagram.artifact_id in recorded_before:
                assert recorded_before[diagram.artifact_id] <= recorded_entities(diagram), diagram.artifact_id

    @pytest.mark.parametrize("dry_run", [True, False])
    def test_a_hand_laid_drawing_refuses_the_deletion_and_is_named(self, flow: Flow, dry_run: bool) -> None:
        relation = relation_drawn(flow.store(), by_hand_laid=True)
        pinned = [d.artifact_id for d in drawn_by(flow.store(), relation) if hand_laid(d)]

        refused = flow.call(f"removing {relation.artifact_id}", lambda: _remove(flow, relation, dry_run=dry_run))

        assert isinstance(refused, ValueError) and all(d in str(refused) for d in pinned), refused
        assert flow.store().get_connection(relation.artifact_id) is not None
