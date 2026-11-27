"""WU-1.1 acceptance: workspace entity ids allocated via the allocator.

Tests cover normalize_diagram_entity_identities directly (the core logic), the step both write
paths share (identified_elements), and a static guard that both call that step.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from src.application.identifier_allocator import DefaultIdentifierAllocator, get_default_allocator
from src.infrastructure.write.artifact_write.diagram_elements import identified_elements
from src.infrastructure.write.artifact_write.diagram_entity_identity import (
    normalize_diagram_entity_identities,
)


def _mock_catalog(prefix: str = "CLF", entity_type: str = "classifier"):
    ui_cfg = MagicMock()
    ui_cfg.identity_scope = "workspace"
    ui_cfg.id_prefix = prefix
    ui_cfg.entity_type = entity_type
    module = MagicMock()
    module.ui_config.diagram_only_types = [ui_cfg]
    catalog = MagicMock()
    catalog.find_diagram_type.return_value = module
    return catalog


# ---------------------------------------------------------------------------
# Core normalization
# ---------------------------------------------------------------------------


def test_missing_id_is_allocated() -> None:
    """An entity with no id gets a CLF@… id allocated."""
    entities, _, _ = normalize_diagram_entity_identities(
        "datatype",
        {"classifier": [{"id": "", "label": "Order"}]},
        [],
        [],
        module_catalog=_mock_catalog(),
        allocator=DefaultIdentifierAllocator(),
    )
    clf = entities["classifier"][0]
    assert clf["id"].startswith("CLF@"), f"Expected CLF@ prefix, got {clf['id']!r}"


def test_valid_id_preserved() -> None:
    """An entity with an already-valid CLF@ id is not modified."""
    valid_id = "CLF@1234567890.AbCd12.order"
    entities, _, _ = normalize_diagram_entity_identities(
        "datatype",
        {"classifier": [{"id": valid_id, "label": "Order"}]},
        [],
        [],
        module_catalog=_mock_catalog(),
        allocator=DefaultIdentifierAllocator(),
    )
    assert entities["classifier"][0]["id"] == valid_id


def test_connection_endpoints_rewritten() -> None:
    """Connection source/target are rewritten to the newly allocated id."""
    old_id = "temp-ref"
    entities, connections, _ = normalize_diagram_entity_identities(
        "datatype",
        {"classifier": [{"id": old_id, "label": "Order"}]},
        [{"id": "c1", "source": old_id, "target": "other"}],
        [],
        module_catalog=_mock_catalog(),
        allocator=DefaultIdentifierAllocator(),
    )
    new_id = entities["classifier"][0]["id"]
    assert connections[0]["source"] == new_id


def test_bindings_rewritten() -> None:
    """Binding references to old id are rewritten to the allocated id."""
    old_id = "temp-ref"
    entities, _, new_bindings = normalize_diagram_entity_identities(
        "datatype",
        {"classifier": [{"id": old_id}]},
        [],
        [{"subject": {"kind": "entity", "id": old_id}}],
        module_catalog=_mock_catalog(),
        allocator=DefaultIdentifierAllocator(),
    )
    new_id = entities["classifier"][0]["id"]
    assert new_bindings[0]["subject"]["id"] == new_id


def test_no_workspace_types_unchanged() -> None:
    """When the module has no workspace types, the payload is returned unchanged."""
    catalog = MagicMock()
    module = MagicMock()
    module.ui_config.diagram_only_types = []  # no workspace types
    catalog.find_diagram_type.return_value = module

    original = {"classifier": [{"id": "no-alloc"}]}
    entities, _, _ = normalize_diagram_entity_identities(
        "archimate", original, [], [],
        module_catalog=catalog,
        allocator=DefaultIdentifierAllocator(),
    )
    assert entities is original


# ---------------------------------------------------------------------------
# Default allocator sanity
# ---------------------------------------------------------------------------


def test_default_allocator_returns_valid_id() -> None:
    """get_default_allocator().allocate returns a prefix@... id."""
    allocator = get_default_allocator()
    result = allocator.allocate(prefix="CLF", name_hint="test")
    assert result.startswith("CLF@"), f"Expected CLF@ prefix, got {result!r}"


# ---------------------------------------------------------------------------
# kept ids: what the diagram already holds is not new
# ---------------------------------------------------------------------------


def test_a_kept_id_is_not_reallocated_whatever_its_form() -> None:
    """An id the stored diagram holds keeps its form; only a new one is allocated."""
    entities, _, _ = normalize_diagram_entity_identities(
        "datatype",
        {"classifier": [{"id": "order", "label": "Order"}, {"id": "draft", "label": "Line"}]},
        [],
        [],
        module_catalog=_mock_catalog(),
        allocator=DefaultIdentifierAllocator(),
        kept_ids=frozenset({"order"}),
    )
    assert entities["classifier"][0]["id"] == "order"
    assert entities["classifier"][1]["id"].startswith("CLF@")


# ---------------------------------------------------------------------------
# The shared step: identified_elements
# ---------------------------------------------------------------------------


def test_identified_elements_keeps_what_the_stored_diagram_holds() -> None:
    """Delegation: the ids `committed_workspace_entity_ids` reads off the stored diagram are kept."""
    stored = {"diagram-entities": {"classifier": [{"id": "order"}]}}
    stated = identified_elements(
        diagram_type="datatype",
        entities={"classifier": [{"id": "order", "label": "Order"}, {"id": "draft", "label": "Line"}]},
        connections=[{"source": "order", "target": "draft"}], bindings=None,
        catalog=_mock_catalog(), stored_frontmatter=stored,
    )
    classifiers = stated.entities["classifier"]
    assert isinstance(classifiers, list)
    allocated = classifiers[1]["id"]
    assert classifiers[0]["id"] == "order" and allocated.startswith("CLF@")
    assert stated.connections == [{"source": "order", "target": allocated}]
    assert stated.bindings is None


def test_identified_elements_treats_every_id_of_a_new_diagram_as_new() -> None:
    stated = identified_elements(
        diagram_type="datatype", entities={"classifier": [{"id": "order", "label": "Order"}]},
        connections=None, bindings=[], catalog=_mock_catalog(), stored_frontmatter=None,
    )
    classifiers = stated.entities["classifier"]
    assert isinstance(classifiers, list) and classifiers[0]["id"].startswith("CLF@")
    assert stated.connections is None and stated.bindings == []


def test_both_write_paths_identify_through_the_one_step() -> None:
    """create_diagram and edit_diagram call the shared step rather than each normalising on its own."""
    root = Path(__file__).parents[3] / "src/infrastructure/write/artifact_write"
    for module in ("diagram.py", "diagram_edit.py"):
        source = (root / module).read_text(encoding="utf-8")
        assert "identified_elements(" in source, module
        assert "normalize_diagram_entity_identities" not in source, module
