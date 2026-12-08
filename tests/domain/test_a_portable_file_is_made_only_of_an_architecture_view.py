"""XC1, XC9: which diagrams may leave as a portable file, and which of an element's attributes go with it.

The allow-list is named, not derived: `module_class` defaults to "architecture" and the confidentiality test
beside it fails open, so a type is portable only because the list names it, and the list may name only
registered architecture types.
"""

from __future__ import annotations

import pytest

from src.domain.diagrams.portable_reading import PORTABLE_DIAGRAM_TYPES, exported_attributes, is_portable
from src.infrastructure.app_bootstrap import build_module_registry


@pytest.fixture(scope="module")
def registered() -> dict[str, str]:
    registry = build_module_registry(complete_vocabulary=True)
    return {str(name): str(dt.module_class) for name, dt in registry.all_diagram_types().items()}


def test_every_portable_type_is_a_registered_architecture_type(registered: dict[str, str]) -> None:
    assert {name: registered.get(name) for name in PORTABLE_DIAGRAM_TYPES} == dict.fromkeys(
        PORTABLE_DIAGRAM_TYPES, "architecture",
    )


def test_no_assurance_type_is_portable(registered: dict[str, str]) -> None:
    assurance = {name for name, module_class in registered.items() if module_class == "assurance"}
    assert assurance, "the premise: the complete vocabulary has assurance types"
    assert not {name for name in assurance if is_portable(name)}


@pytest.mark.parametrize("diagram_type", ["gsn", "matrix", "sequence", "activity", "datatype", "", None, "c4"])
def test_a_type_the_list_does_not_name_is_not_portable(diagram_type: str | None) -> None:
    assert not is_portable(diagram_type)


def test_the_stored_attributes_with_a_value_leave_as_text() -> None:
    stored: dict[str, object] = {
        "risk": 5, "team": "Dispatch", "live": True, "tags": ["a", "b"], "empty": "", "none": None,
    }

    assert exported_attributes(stored) == {"risk": "5", "team": "Dispatch", "live": "yes", "tags": "a, b"}
