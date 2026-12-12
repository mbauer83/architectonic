"""An authoring flow over MCP, on a copy of the self-model, leaves it as whole as it found it.

Two elements are merged: the relations of one are moved onto the other, every diagram that drew the
first draws the second instead, those diagrams are re-synced and arranged, and the first is deleted.
Then an element several diagrams draw is deleted outright. Each tool is called in-process, as an
author's MCP client reaches it, and after every step the repository is held to what a step may not do:

* introduce an error the verifier reports;
* leave a diagram whose stored id lists say something other than what its body draws;
* change any file, when the call was refused.

The elements are chosen from the copy by their shape — an element several diagrams draw, a second of
the same type — never by name, so the flow follows the model as it grows. Nothing here counts it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from src.domain.artifact_id import stable_id
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_wire import ArrangeIntent
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.authoring_flows import Flow, refused_in_band
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available
from tests.support.self_model_fixtures import AwkwardModel

INTENTS = TypeAdapter(list[ArrangeIntent])


@pytest.fixture
def flow(self_model: Path) -> Flow:
    return Flow.over(self_model)


def _diagrams_drawing(store: Any, entity_id: str) -> list[Any]:
    wanted = stable_id(entity_id)
    return [
        diagram for diagram in store.list_diagrams()
        if wanted in {stable_id(str(item)) for item in diagram.extra.get("entity-ids-used") or []}
    ]


def _diagrams_recording_relations_of(store: Any, entity_id: str) -> list[Any]:
    """Diagrams that record a relation of the entity, whether or not they draw the entity itself."""
    return [
        diagram
        for connection in store.find_connections_for(entity_id)
        for diagram in store.diagrams_referencing_artifact(connection.artifact_id)
    ]


def _reconciled(diagram: Any) -> bool:
    from src.application.verification.drawn_relations import diagram_body_is_reconcile_owned  # noqa: PLC0415

    fm = parse_diagram_file(diagram.path).frontmatter
    return diagram_body_is_reconcile_owned(fm, process_runtime_catalogs().diagram_types)


def _merge_pair(store: Any) -> tuple[Any, Any]:
    """An element several reconciled diagrams draw, and another of its type that some diagram draws too."""
    drawn = {
        entity.artifact_id: [d for d in _diagrams_drawing(store, entity.artifact_id) if _reconciled(d)]
        for entity in store.list_entities()
    }
    # The smallest such element: the flow is the same over two diagrams as over twenty, and cheaper.
    candidates = sorted(
        (entity for entity in store.list_entities() if len(drawn[entity.artifact_id]) >= 2),
        key=lambda entity: (
            len(drawn[entity.artifact_id]), len(store.find_connections_for(entity.artifact_id)), entity.artifact_id,
        ),
    )
    for merged in candidates:
        for survivor in candidates:
            if survivor.artifact_type == merged.artifact_type and survivor.artifact_id != merged.artifact_id:
                return merged, survivor
    pytest.fail("the self-model has no two elements of one type that several diagrams draw")


def _hand_laid(diagram: Any) -> bool:
    return parse_diagram_file(diagram.path).frontmatter.get("manual-layout") is True


def _deletable_drawn(store: Any, *, avoiding: str, by_hand_laid: bool) -> Any:
    """An element several diagrams draw, drawn by a hand-laid diagram or by none, as *by_hand_laid* asks.

    Incoming relations do not disqualify it, they only rank it lower: the batch that deletes it deletes
    them too (`_batch_delete`), as an author's would. Requiring an element nothing relates to made the
    flow depend on the model happening to hold an unrelated one, and relating it is ordinary authoring."""
    candidates = [
        entity for entity in store.list_entities()
        if entity.artifact_id != avoiding
        and len(drawn := _diagrams_drawing(store, entity.artifact_id)) >= 2
        and any(_hand_laid(d) for d in drawn) == by_hand_laid
    ]
    if not candidates:
        pytest.fail(f"the self-model has no element as this flow needs (hand-laid: {by_hand_laid})")
    # The fewest incoming relations first — an element that is a scope or a hub is not what this asks
    # about — then the most diagrams, which is what makes the deletion worth watching.
    return min(candidates, key=lambda e: (
        len(store.find_connections_for(e.artifact_id, direction="inbound")),
        -len(_diagrams_drawing(store, e.artifact_id)),
        e.artifact_id,
    ))


def _move_relations(flow: Flow, merged: Any, survivor: Any) -> None:
    """Every relation of *merged* removed from it and restated on *survivor*, one call at a time.

    Removed first: a relation that claims its target exclusively (composition) is refused a second
    source while the first still holds it, which is the product right and the order an author learns.
    """
    store = flow.store()
    held = {(c.source, c.conn_type, c.target) for c in store.find_connections_for(survivor.artifact_id)}
    for connection in store.find_connections_for(merged.artifact_id):
        removed = flow.call(f"removing {connection.artifact_id}", lambda c=connection: mcp.artifact_edit_connection(
            source_entity=c.source, target_entity=c.target, connection_type=c.conn_type, operation="remove",
            dry_run=False, repo_root=flow.root,
        ))
        assert isinstance(removed, dict) and removed["wrote"], removed
        source = survivor.artifact_id if connection.source == merged.artifact_id else connection.source
        target = survivor.artifact_id if connection.target == merged.artifact_id else connection.target
        if source == target or (source, connection.conn_type, target) in held:
            continue
        def restate(c: Any = connection, s: str = source, t: str = target) -> dict[str, object]:
            return mcp.artifact_add_connection(
                source_entity=s, connection_type=c.conn_type, target_entity=t, dry_run=False, repo_root=flow.root,
            )

        added = flow.call(f"restating {connection.artifact_id} on {survivor.artifact_id}", restate)
        # A restatement the ontology refuses for the survivor is the author's to resolve, not this flow's.
        if isinstance(added, dict):
            assert added["wrote"], added
            held.add((source, connection.conn_type, target))


def _redraw(flow: Flow, diagram: Any, merged: Any, survivor: Any) -> Any:
    """The diagram without the merged element, the way an author changes a diagram of its kind.

    A diagram the reconcile owns has its membership restated with the survivor in the merged element's
    place — and a hand-laid one is first handed back to the generator, since its body cannot be
    restated by a membership. A diagram that binds its parts to the model has the merged element's
    bindings detached.
    """
    parsed = parse_diagram_file(diagram.path)
    if not _reconciled(diagram):
        detached = None
        for binding in parsed.bindings:
            if binding.target.entity_id and stable_id(binding.target.entity_id) == stable_id(merged.artifact_id):
                detached = mcp.artifact_edit_diagram(
                    artifact_id=diagram.artifact_id, mode="detach-binding", binding_id=binding.id, dry_run=False,
                    repo_root=flow.root,
                )
        return detached
    recorded = [str(item) for item in parsed.frontmatter.get("entity-ids-used") or []]
    kept = [item for item in recorded if stable_id(item) != stable_id(merged.artifact_id)]
    if stable_id(survivor.artifact_id) not in {stable_id(item) for item in kept}:
        kept.append(survivor.artifact_id)
    return mcp.artifact_edit_diagram(
        artifact_id=diagram.artifact_id, entity_ids=kept, dry_run=False, repo_root=flow.root,
        **({"manual_layout": False} if _hand_laid(diagram) else {}),
    )


def _arrange(flow: Flow, diagram: Any) -> object:
    """Two of the diagram's elements aligned, as an author arranging it does: read the layout, then arrange."""
    read = read_whole_layout(diagram.artifact_id, repo_root=flow.root)
    keys = [str(row["key"]) for row in read["elements"]][:2]  # type: ignore[union-attr]
    if len(keys) < 2:
        return None
    return artifact_arrange_diagram(
        artifact_id=diagram.artifact_id, dry_run=False, repo_root=flow.root,
        intents=INTENTS.validate_python([{"intent": "align", "keys": keys, "edge": "left"}]),
    )


def _drawing(store: Any, merged: Any, survivor: Any) -> list[Any]:
    """Every diagram a merge of the two touches: those drawing either, and those recording a relation of
    the merged one without drawing it."""
    found = {d.artifact_id: d for d in (*_diagrams_drawing(store, merged.artifact_id),
                                       *_diagrams_drawing(store, survivor.artifact_id),
                                       *_diagrams_recording_relations_of(store, merged.artifact_id))}
    return [found[key] for key in sorted(found)]


def _merge(flow: Flow, merged: Any, survivor: Any, *, arranged: int) -> list[Any]:
    """Merge *merged* into *survivor* as an author does, holding the repository after every step; then
    arrange *arranged* of the reconciled diagrams it touched. Answers the diagrams it touched."""
    drawing = _drawing(flow.store(), merged, survivor)
    # The pictures first: a diagram that draws the merged element draws the survivor instead, which
    # takes the merged element's relations out of the picture before they leave the model.
    for diagram in drawing:
        if stable_id(merged.artifact_id) in {stable_id(str(i)) for i in diagram.extra.get("entity-ids-used") or []}:
            flow.step(f"redrawing {diagram.artifact_id}", lambda d=diagram: _redraw(flow, d, merged, survivor))
    # Then the model, and every picture re-synced to it: a projection follows its scope on the sync.
    _move_relations(flow, merged, survivor)
    for diagram in drawing:
        synced = flow.call(f"re-syncing {diagram.artifact_id}", lambda d=diagram: mcp.artifact_edit_diagram(
            artifact_id=d.artifact_id, puml="auto-sync", dry_run=False, repo_root=flow.root))
        assert isinstance(synced, dict), synced
    flow.check(f"merging {merged.artifact_id} into {survivor.artifact_id}, every drawing re-synced")
    # Arranging draws the picture through PlantUML, so a few stand for the rest.
    for diagram in [d for d in drawing if _reconciled(d)][:arranged]:
        flow.step(f"arranging {diagram.artifact_id}", lambda d=diagram: _arrange(flow, d))
    deleted = flow.step(f"deleting {merged.artifact_id}", lambda: mcp.artifact_delete_entity(
        artifact_id=merged.artifact_id, dry_run=False, repo_root=flow.root))
    assert isinstance(deleted, dict) and deleted["wrote"], deleted
    assert flow.store().get_entity(merged.artifact_id) is None
    return drawing


@pytest.mark.skipif(not plantuml_available(), reason="arranging reads the rendered geometry; plantuml.jar not found")
def test_merging_two_elements_and_deleting_a_drawn_one_keeps_the_model_whole(flow: Flow) -> None:
    merged, survivor = _merge_pair(flow.store())
    _merge(flow, merged, survivor, arranged=2)

    # An element several diagrams draw, deleted the two ways an author has: alone, which is refused
    # while anything still draws it, and in a batch that re-syncs the diagrams that do.
    store = flow.store()
    widely_drawn = _deletable_drawn(store, avoiding=survivor.artifact_id, by_hand_laid=False)
    drawn_by = sorted(d.artifact_id for d in _diagrams_drawing(store, widely_drawn.artifact_id))
    refused = flow.step(f"deleting {widely_drawn.artifact_id} alone", lambda: mcp.artifact_delete_entity(
        artifact_id=widely_drawn.artifact_id, dry_run=False, repo_root=flow.root))
    assert isinstance(refused, ValueError) and all(stable_id(d) in str(refused) for d in drawn_by), refused
    batch = flow.step(f"deleting {widely_drawn.artifact_id} in a batch that re-syncs its diagrams",
                      lambda: _batch_delete(flow, widely_drawn.artifact_id))
    assert not refused_in_band(batch) and flow.store().get_entity(widely_drawn.artifact_id) is None, batch
    assert _diagrams_drawing(flow.store(), widely_drawn.artifact_id) == []

    # A hand-laid diagram keeps its body through a sync, so it cannot be re-synced out of drawing an
    # element: the batch is refused, names the diagram, and changes nothing.
    pinned = _deletable_drawn(flow.store(), avoiding=survivor.artifact_id, by_hand_laid=True)
    hand_laid = [d.artifact_id for d in _diagrams_drawing(flow.store(), pinned.artifact_id) if _hand_laid(d)]
    batch = flow.step(f"deleting {pinned.artifact_id}, which a hand-laid diagram draws, in a batch",
                      lambda: _batch_delete(flow, pinned.artifact_id))
    assert refused_in_band(batch) and all(d in str(batch) for d in hand_laid), batch
    assert flow.store().get_entity(pinned.artifact_id) is not None


def _batch_delete(flow: Flow, artifact_id: str) -> dict[str, object]:
    """The element and every relation that reaches it, deleted in one batch that re-syncs their diagrams."""
    incoming = [
        {"op": "delete_connection", "source_entity": rec.source, "connection_type": rec.conn_type,
         "target_entity": artifact_id}
        for rec in flow.store().find_connections_for(artifact_id, direction="inbound")
    ]
    return mcp.artifact_bulk_delete(
        items=[*incoming, {"op": "delete_entity", "artifact_id": artifact_id}], auto_sync_diagrams=True,
        dry_run=False, repo_root=flow.root,
    )


@pytest.mark.skipif(not plantuml_available(), reason="the arranged shape reads the rendered geometry")
def test_merging_the_pair_the_awkward_shapes_draw_keeps_the_model_whole(awkward_model: AwkwardModel) -> None:
    """The same merge over the pair every awkward shape draws: a sequence whose lifeline is bound to it,
    a derived view, an arranged diagram and a hand-laid one."""
    flow = Flow.over(awkward_model.repo)
    store = flow.store()
    merged, survivor = (store.get_entity(item) for item in awkward_model.shapes.pair)

    touched = _merge(flow, merged, survivor, arranged=1)

    assert set(awkward_model.shapes.diagrams) <= {d.artifact_id for d in touched}
    for diagram in awkward_model.shapes.diagrams:
        assert flow.store().get_diagram(diagram) is not None, f"{diagram} was lost by the merge"
