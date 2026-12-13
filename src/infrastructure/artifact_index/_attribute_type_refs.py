"""Which classifier each attribute of a datatype diagram is typed by.

The index stores these rows so "which diagrams use this type" is a lookup. One reader, used by the full
scan and by the incremental update alike.
"""

from __future__ import annotations

from src.domain.ontology_representation.artifact_types import DiagramRecord

#: (classifier id, attribute name, id of the classifier the attribute is typed by)
AttributeTypeRef = tuple[str, str, str]


def _dicts(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _classifier_typed(classifier_id: str, attribute: dict) -> AttributeTypeRef | None:
    type_ref = attribute.get("type")
    if not isinstance(type_ref, dict) or type_ref.get("kind") != "classifier":
        return None
    type_id, name = str(type_ref.get("id") or ""), str(attribute.get("name") or "")
    return (classifier_id, name, type_id) if type_id and name else None


def attribute_type_refs(diagram: DiagramRecord) -> list[AttributeTypeRef]:
    """The classifier-typed attributes a datatype diagram declares; empty for any other diagram."""
    if diagram.diagram_type != "datatype":
        return []
    declared = diagram.extra.get("diagram-entities")
    classifiers = _dicts(declared.get("classifier")) if isinstance(declared, dict) else []
    return [
        ref
        for classifier in classifiers
        for attribute in _dicts(classifier.get("attributes"))
        if (ref := _classifier_typed(str(classifier.get("id") or ""), attribute)) is not None
    ]
