"""What a write maintains is drawn from the whole model, whoever made the write.

A diagram type reads the model as whoever the drawing is for (`shared_artifact_index_as_read`): a lifeline
bound to an element its reader may not read is headed by its own id. A write also redraws what it leaves
behind — the diagrams of another space that drew what it deleted are reconciled (`hidden_dependents`), and
a relation's deletion redraws every diagram that drew it — and those are drawn for *their* readers. Read as
the writer reads, such a redraw would head another space's lifelines by their ids and drop its own scope.
So maintenance reads as the system does, and the writer's reading is back when it ends.
"""

from __future__ import annotations

from pathlib import Path

from src.application.artifacts.visibility import Readable, VisibilityScope, reader_scope, reading_with
from src.diagram_types.sequence._lifelines import bound_names
from src.infrastructure.write.artifact_write.single_write import maintaining
from tests.support.scoped_corpus import OPEN_A, SHUT_A, two_group_repository

_FRONT = VisibilityScope.of(Readable("engagement", kind, frozenset({"open"})) for kind in ("entity", "connection"))
_LIFELINES = [{"id": "ours", "entity_id": SHUT_A}, {"id": "hers", "entity_id": OPEN_A}]


def test_a_lifeline_is_headed_as_its_reader_may_read_it(tmp_path: Path) -> None:
    root = two_group_repository(tmp_path)

    with reading_with(lambda: _FRONT):
        drawn = bound_names(_LIFELINES, root)

    assert drawn == {"hers": "Widget Alpha"}


def test_what_maintenance_redraws_is_headed_from_the_whole_model(tmp_path: Path) -> None:
    root = two_group_repository(tmp_path)

    with reading_with(lambda: _FRONT):
        with maintaining():
            maintained = bound_names(_LIFELINES, root)
            maintained_with = reader_scope()
        after = reader_scope()

    assert maintained == {"ours": "Widget Gamma", "hers": "Widget Alpha"}
    assert maintained_with.is_unrestricted
    assert after == _FRONT
