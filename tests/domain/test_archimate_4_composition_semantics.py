"""Composition/aggregation parity (ArchiMate 4 spec §5.1.2): a composition relationship is
allowed in exactly the same cases where an aggregation relationship would be allowed."""

from __future__ import annotations

import pytest

from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.ontologies.archimate_4._loader import _PACKAGE_DIR, load_archimate_4_module


@pytest.mark.verifies("REQ@1712870400.KeGCZE")
def test_composition_permitted_wherever_aggregation_is() -> None:
    module = load_archimate_4_module(_PACKAGE_DIR)
    rules = module.permitted_relationships

    aggregation_pairs = set()
    composition_pairs = set()
    for src, entries in rules.by_source().items():
        for tgt, conn in entries:
            if conn == "archimate-aggregation":
                aggregation_pairs.add((str(src), str(tgt)))
            elif conn == "archimate-composition":
                composition_pairs.add((str(src), str(tgt)))

    missing_composition = aggregation_pairs - composition_pairs
    assert missing_composition == set(), (
        f"composition must be permitted wherever aggregation is (spec §5.1.2): {sorted(missing_composition)}"
    )


def test_a_node_does_not_aggregate_an_artifact() -> None:
    """The specification lists no aggregation between a node and an artifact, directly or derived;
    assignment is its deployment relation. The catalogue once kept the pair as a direct rule, the
    one exception to the invariant above, for models written while it was the only path offered."""
    module = load_archimate_4_module(_PACKAGE_DIR)
    rules = module.permitted_relationships
    node, artifact = EntityTypeName("technology-node"), EntityTypeName("artifact")

    assert not rules.permits(node, artifact, ConnectionTypeName("archimate-aggregation"))
    assert rules.permits(node, artifact, ConnectionTypeName("archimate-assignment"))
