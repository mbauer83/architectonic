"""A staged diagram is found as referring to a relation under any spelling of it, as a live one is.

The live index matches a reference under `canonical_reference_key`, which reaches both ends of a
relation; the staging overlay matched a diagram it had rewritten by the exact string. A relation recorded
with short ends was not found from its long form, so a write that asked, after reconciling a diagram,
whether it still drew a relation was told it did not.
"""

from __future__ import annotations

from pathlib import Path

from src.domain.ontology_representation.artifact_types import DiagramRecord
from src.infrastructure.write.artifact_write.staged_state import _diagram_refs

_SHORT = "ACT@1712870400.Nn7Oo7---APP@1776149382.lmO0mp@@archimate-association"
_LONG = "ACT@1712870400.Nn7Oo7.architect---APP@1776149382.lmO0mp.gui-authoring-tool@@archimate-association"


def _recording(*references: str) -> DiagramRecord:
    return DiagramRecord(
        "ARC@1700000000.dIaGrm.d", "diagram", "D", "archimate-layered", "0.1.0", "active", Path("d.puml"),
        {"connection-ids-used": list(references), "entity-ids-used": ["ACT@1712870400.Nn7Oo7"]},
    )


def test_a_relation_recorded_short_is_found_from_its_long_form() -> None:
    assert _diagram_refs(_recording(_SHORT), _LONG)


def test_a_relation_recorded_long_is_found_from_its_short_form() -> None:
    assert _diagram_refs(_recording(_LONG), _SHORT)


def test_an_entity_is_found_from_its_long_form() -> None:
    assert _diagram_refs(_recording(), "ACT@1712870400.Nn7Oo7.architect")


def test_another_relation_is_not_found() -> None:
    assert not _diagram_refs(_recording(_SHORT), _SHORT.replace("association", "serving"))
