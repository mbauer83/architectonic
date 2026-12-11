"""Typed property values, judged as the properties of the entity that would hold them.

An entity file holds its properties as cells of text, and the verifier reads them by the type the
attribute schema declares. Whatever holds the values before an entity does — a scratchpad note about to
be lifted, a candidate's operation about to be recorded — holds them typed. Each is told here what the
write of the entity would be told: the values are encoded by the property codec, as that write encodes
them, and judged by the verifier's own rule (`stated_property_issues`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from src.application.verification._verifier_rules_schema import stated_property_issues
from src.application.verification.artifact_verifier_types import Issue, Severity
from src.domain.ontology_representation.property_value import encode

#: The effective attribute schema of an element type under the specializations applied to it, or
#: `None` where nothing declares one — which is a free schema, and nothing is checked.
AttributeSchemaSource = Callable[[str, Sequence[str]], Mapping[str, Any] | None]

#: The verifier's code for a property value that cannot be read as its declared type. Used for the
#: one case the verifier never meets, because the entity write fails before it is reached: a value
#: no property cell can hold at all.
UNREADABLE_VALUE = "E042"


def adhoc_attribute_types(values: Mapping[str, object]) -> dict[str, str]:
    """The type each value was written as, where it is not text.

    An entity states the type of an attribute its schema does not declare beside its properties,
    and reads the cell as text when it states none. Typed values carry the statement themselves, so it is
    read off them — which is what lets a number or a list still be one on the entity. A schema-declared
    attribute ignores it: its type is the schema's.
    """
    return {str(name): kind for name, value in values.items() if (kind := _written_as(value))}


def _written_as(value: object) -> str:
    match value:
        case bool():
            return "boolean"
        case int():
            return "integer"
        case float():
            return "number"
        case list():
            return "array"
        case _:
            return ""


def typed_property_issues(
    values: Mapping[str, object], schema: Mapping[str, Any], *, artifact_type: str,
) -> list[Issue]:
    """What the attribute schema of *artifact_type* says about *values*, as the entity write would hear it."""
    cells = as_cells(values)
    unreadable = [
        Issue(Severity.ERROR, UNREADABLE_VALUE, (
            f"Attribute '{name}' holds a {type(value).__name__}, which no property can: a "
            "property is text, a number, true or false, or a list of those."
        ), "")
        for name, value in values.items() if str(name) not in cells
    ]
    return [*unreadable, *stated_property_issues(
        cells, schema, artifact_type=artifact_type, attribute_types=adhoc_attribute_types(values), loc="",
    )]


def as_cells(values: Mapping[str, object]) -> dict[str, str]:
    """Each value as the property cell the entity write would store it in; one no cell can hold is left out."""
    cells: dict[str, str] = {}
    for name, value in values.items():
        try:
            cells[str(name)] = encode(value)  # type: ignore[arg-type]  # left out if not one
        except TypeError:
            continue
    return cells
