"""Create and edit bind a diagram's elements through one step, `bound_elements`.

Each spelled it out — normalise the bindings, strip the shorthand, serialise for the layout and again
for the frontmatter — and the two copies were identical, which is what made them one step.
"""

from __future__ import annotations

from pathlib import Path

from src.infrastructure.write.artifact_write.coerce import mapping_entries
from src.infrastructure.write.artifact_write.diagram_elements import bound_elements


def test_shorthand_on_an_item_becomes_an_explicit_binding_and_leaves_the_item() -> None:
    entities = {"nodes": [{"id": "n1", "name": "Node", "entity_id": "APP@1.a.app"}]}

    bound = bound_elements(entities, None)

    assert bound.entities == {"nodes": [{"id": "n1", "name": "Node"}]}
    assert len(bound.bindings) == 1
    assert bound.stored_bindings == bound.raw_bindings and bound.raw_bindings


def test_elements_without_bindings_store_no_bindings_block() -> None:
    bound = bound_elements({"nodes": [{"id": "n1", "name": "Node"}]}, [])

    assert bound.bindings == [] and bound.raw_bindings == [] and bound.stored_bindings is None


def test_no_elements_bind_to_nothing() -> None:
    bound = bound_elements(None, None)

    assert bound.entities is None and bound.bindings == []


def test_both_write_paths_bind_through_the_one_step() -> None:
    root = Path(__file__).parents[3] / "src/infrastructure/write/artifact_write"
    for module in ("diagram.py", "diagram_edit.py"):
        source = (root / module).read_text(encoding="utf-8")
        assert "bound_elements(" in source, module
        assert "strip_diagram_shorthand" not in source and "normalize_bindings(" not in source, module


def test_mapping_entries_keeps_only_mappings_of_a_list() -> None:
    assert mapping_entries([{"a": 1}, "x", {"b": 2}]) == [{"a": 1}, {"b": 2}]
    assert mapping_entries({"a": 1}) == [] and mapping_entries(None) == []
