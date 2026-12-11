"""What a candidate is told when an operation is recorded that the write of it would refuse.

A candidate recorded relations the ontology forbids and properties the attribute schema refuses, and its
author learned of each only when the candidate was applied. Both are known when the operation is
recorded: the types of a relation's ends are read from the model with the candidate's stack laid over it,
and a property's schema is its element type's.

**Asked of the owners the write path asks**, so a recorded operation is refused in the words its write
would be: whether a relationship is permitted of `relationship_refusal` over the connection catalogue,
with a stored end read as the connection write reads it (`effective_endpoint`); a property value of
`typed_property_issues`, the verifier's rule, over the repository's effective attribute schema.

Only what the write itself refuses is refused here, and only for the operations a record changes: an
operation already recorded is the dry run's to judge, so a candidate holding one can still be corrected
one operation at a time. What needs the model as the whole batch leaves it — a second whole for a part,
an inadmissible leg of a junction — stays with the apply and its dry run.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from src.application.change_sets.operations import (
    AddConnection,
    CreateEntity,
    EditEntity,
    MalformedChangeSet,
    Operation,
)
from src.application.change_sets.reading import ModelReading
from src.application.global_reference_endpoints import effective_endpoint
from src.application.modeling.relationship_refusal import unpermitted_relationship
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.artifact_verifier_types import Severity
from src.application.verification.typed_property_values import AttributeSchemaSource, typed_property_issues
from src.domain.modules.module_types import ConnectionTypeName
from src.infrastructure.app_bootstrap import get_module_registry, process_runtime_catalogs
from src.infrastructure.verification.attribute_schema_source import repository_attribute_schema

_PROPERTIES = "properties"


def refuse_what_the_write_refuses(
    recorded: Sequence[Operation], composed: ModelReading, registry: ArtifactRegistry, root: Path,
) -> None:
    """Refuse *recorded*, the operations a record adds or changes, where the write of one would be refused.

    *composed* is the model with the candidate's stack and the candidate itself laid over it. Every reason
    is stated, one to a line, each led by the operation it refuses.
    """
    schema_of = repository_attribute_schema(root)
    refusals = [
        f"{_what(operation)}: {reason}"
        for operation in recorded
        for reason in _reasons(operation, composed, registry, schema_of)
    ]
    if refusals:
        raise MalformedChangeSet("\n".join(refusals))


def _reasons(
    operation: Operation, composed: ModelReading, registry: ArtifactRegistry, schema_of: AttributeSchemaSource,
) -> Iterator[str]:
    match operation:
        case AddConnection():
            yield from _relation_refusal(operation, composed, registry)
        case CreateEntity():
            yield from _property_refusals(operation.reference, composed, schema_of)
        case EditEntity(field=field) if field == _PROPERTIES:
            yield from _property_refusals(operation.target, composed, schema_of)
        case _:
            return


def _relation_refusal(relation: AddConnection, composed: ModelReading, registry: ArtifactRegistry) -> Iterator[str]:
    kind = relation.address.connection_type
    if get_module_registry().find_connection_type(ConnectionTypeName(kind)) is None:
        yield f"Unknown connection type: {kind!r}"
        return
    source = _end(relation.address.source_entity, composed, registry)
    target = _end(relation.address.target_entity, composed, registry)
    if source is None or target is None:
        return  # an end that is nowhere is the standing's to report, in its own words
    through_reference = source[1] or target[1]
    refusal = unpermitted_relationship(
        process_runtime_catalogs().connections, kind, source[0], target[0],
        note=" (resolved through the global reference)" if through_reference else "",
    )
    if refusal:
        yield refusal


def _end(reference: str, composed: ModelReading, registry: ArtifactRegistry) -> tuple[str, bool] | None:
    """The type an end is judged as and whether that is through a global reference; None where it is nowhere."""
    stored = effective_endpoint(registry, reference)
    if stored.entity_type:
        return stored.entity_type, stored.is_global_reference
    values = composed.entity(reference)
    created_as = str((values or {}).get("artifact_type") or "")
    return (created_as, False) if created_as else None


def _property_refusals(reference: str, composed: ModelReading, schema_of: AttributeSchemaSource) -> Iterator[str]:
    """What the attribute schema refuses of the properties *reference* holds once the candidate is laid over."""
    values = composed.entity(reference) or {}
    artifact_type, properties = str(values.get("artifact_type") or ""), values.get(_PROPERTIES)
    if not artifact_type or not isinstance(properties, dict) or not properties:
        return
    specializations = values.get("specializations") or ()
    applied = [str(one) for one in specializations] if isinstance(specializations, list | tuple) else []
    schema = schema_of(artifact_type, applied)
    if schema is None:
        return
    for issue in typed_property_issues(properties, schema, artifact_type=artifact_type):
        if issue.severity is Severity.ERROR:
            yield f"{issue.code}: {issue.message}"


def _what(operation: Operation) -> str:
    match operation:
        case AddConnection(address=address):
            return f"add_connection {address.source_entity} {address.connection_type} {address.target_entity}"
        case CreateEntity():
            return f"create_entity {operation.artifact_id or operation.ref}"
        case EditEntity(target=target, key=key):
            return f"edit_entity {target} {_PROPERTIES}[{key}]"
        case _:
            return type(operation).__name__
