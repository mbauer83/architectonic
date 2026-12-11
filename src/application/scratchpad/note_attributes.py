"""A note's attributes, checked as the properties of the entity it would become.

A note may carry attributes from the moment it exists, and below the level where its meta-ontology
attaches a schema they are free: nothing can say what they should be yet. Once the note reaches a
level that carries attributes, the schema of what it has become applies — the same effective schema
an entity of that type and specialization is verified against, resolved by the same owner, and its
values judged by the verifier's own rule. So what the canvas shows about an attribute before a lift
is what the write of the entity would say after it.

Two tiers, as everywhere on this surface. A value the write itself refuses — one that cannot be read
as the type the schema declares — blocks the lift, with the verifier's code. Everything the write
accepts and warns about warns here, and so does an attribute the schema does not declare: it is
carried as an ad-hoc property, which is permitted and worth knowing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from src.application.verification.artifact_verifier_types import Severity
from src.application.verification.typed_property_values import AttributeSchemaSource, as_cells, typed_property_issues
from src.domain.ontology_representation.classification_levels import ClassificationLevel
from src.domain.scratchpad import Note, NoteFinding, attribute_level_of


def free_attribute_schema(_element_type: str, _specializations: Sequence[str]) -> None:
    """No type declares a schema. What a caller with no repository to ask is given."""
    return None


def attribute_findings(
    note: Note,
    levels: Sequence[ClassificationLevel],
    schema_of: AttributeSchemaSource,
) -> tuple[NoteFinding, ...]:
    """What the attribute schema says about this note's attributes, or nothing.

    Nothing for a note below every level that carries attributes, for one with no attributes, and
    for one already tied to the model — the entity is the authority on its own properties, and a
    lift does not rewrite it.
    """
    level = attribute_level_of(note, levels)
    if level is None or not note.attributes or not note.element_type or note.model_ref is not None:
        return ()
    # The deepest reached level decides which schema: at the type the type's own, below it the
    # type's merged with the specialization's.
    applied = [note.specialization] if level.source == "specializations" and note.specialization else []
    schema = schema_of(note.element_type, applied)
    if schema is None:
        return ()
    declared: Mapping[str, Any] = schema.get("properties") or {}
    return (
        *(
            NoteFinding(message=issue.message, blocks=issue.severity is Severity.ERROR, code=issue.code)
            for issue in typed_property_issues(note.attributes, schema, artifact_type=note.element_type)
        ),
        *(
            NoteFinding(message=(
                f"Attribute '{name}' is not declared for {note.element_type}; it is carried as an "
                "ad-hoc property."
            ))
            for name in sorted(as_cells(note.attributes)) if name not in declared
        ),
    )
