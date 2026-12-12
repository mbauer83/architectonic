"""Result-assembly helpers for ``EvaluateViewpoint``: matrix axis membership, and the ordered
witness chain of one derived connection, read on its own."""

from __future__ import annotations

from collections.abc import Sequence

from src.application.modeling.stored_relationship_standing import StoredStanding, stored_standing
from src.application.viewpoints.execution_result import MatrixAxisIds
from src.application.viewpoints.ports import RepositoryReadAccess
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.viewpoints.viewpoint_condition_validation import RegistrySnapshot
from src.domain.viewpoints.viewpoint_criteria_evaluation import evaluate_entity_criteria
from src.domain.viewpoints.viewpoint_witness_steps import WitnessStep, order_witness_steps
from src.domain.viewpoints.viewpoints import PresentationSpec


def matrix_axis_ids(
    presentation: PresentationSpec | None,
    retained_entities: list[EntityRecord],
    *,
    read_access: RepositoryReadAccess,
    registries: RegistrySnapshot,
) -> tuple[MatrixAxisIds | None, frozenset[str]]:
    if presentation is None or presentation.representation != "matrix":
        return None, frozenset()
    if presentation.row_criteria is None or presentation.column_criteria is None:
        return None, frozenset()
    drift: set[str] = set()
    rows: list[str] = []
    columns: list[str] = []
    for record in retained_entities:
        row_outcome = evaluate_entity_criteria(
            presentation.row_criteria, record, read_access=read_access, registries=registries
        )
        drift |= row_outcome.schema_drift
        if row_outcome.matched:
            rows.append(record.artifact_id)
        column_outcome = evaluate_entity_criteria(
            presentation.column_criteria, record, read_access=read_access, registries=registries
        )
        drift |= column_outcome.schema_drift
        if column_outcome.matched:
            columns.append(record.artifact_id)
    return MatrixAxisIds(row_entity_ids=tuple(sorted(rows)), column_entity_ids=tuple(sorted(columns))), frozenset(drift)


def ordered_witness_chain(
    source: str, target: str, via_connection_ids: Sequence[str], read_access: RepositoryReadAccess,
) -> tuple[WitnessStep, ...]:
    """A derived connection's witness chain, as an ordered source-to-target walk.

    Read per connection, for whoever shows one: an execution's rows carry `via_connection_ids`, the
    key, and stating every row's ordered chain was most of an execution's bytes. Empty when a witness
    was deleted since the derivation — the chain is unavailable, which a reader says as such.
    """
    records = tuple(
        record for connection_id in via_connection_ids
        if (record := read_access.get_connection(connection_id)) is not None
    )
    if not via_connection_ids or len(records) != len(via_connection_ids):
        return ()
    return order_witness_steps(source, target, records)


def modelled_standing(
    connection: ConnectionRecord | None, read_access: RepositoryReadAccess, registries: RegistrySnapshot,
) -> StoredStanding | None:
    """Whether the ontology holds a modelled connection's relationship directly or derives it.

    None for a connection the execution derived — it has no record — and where the snapshot carries
    no connection catalogue to ask.
    """
    if connection is None or registries.relationship_standing is None:
        return None
    return stored_standing(
        registries.relationship_standing, read_access, connection.source, connection.target, connection.conn_type
    )
