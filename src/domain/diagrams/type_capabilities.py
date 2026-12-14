"""What a diagram of one type can do, as every surface that lists diagram types answers it.

The type list (`GET /api/diagram-types`) and help each spelled this, and help spelled one entry of six: a
caller reading help learned that a type is not arranged on the canvas, or does not leave as a portable
file, from the refusal. One statement, read by both.
"""

from __future__ import annotations

from src.domain.diagrams.portable_reading import is_portable
from src.domain.diagrams.reading_offer import served_reading
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule


def served_capabilities(key: str, kind: DiagramTypeModule) -> dict[str, object]:
    """The capabilities of the diagram type *kind*, catalogued as *key*, as they are served."""
    return {
        "hosts_candidates": kind.hosts_candidates,
        "draws_occurrences": kind.draws_occurrences,
        "restyles_by_attribute": kind.restyles_by_attribute,
        "arranges_on_canvas": kind.arranges_on_canvas,
        "edits_content_on_canvas": kind.edits_content_on_canvas,
        "leaves_as_portable_file": is_portable(key, kind.portable_contents),
        "reading": served_reading(kind.reading),
    }
