"""Copying assurance content into engagement content is a recorded, accepted risk (7.4).

A token's clearance is its user's, and nothing bars a user, or an agent the user has given access, from
carrying what they may read in the assurance store into engagement content. That is accepted, as the
plain-HTTP acceptance is, and stated in the STPA-Sec analysis as a risk with treatment `accept`: it
assesses the hazard of a principal reading content outside its grant, is treated by the controls that
bound it (clearance on every read, the TLP cap over HTTP, token scope and expiry, first-use flags, read
counts in the decision log), and the system owner is accountable for it.

The record is authored in the deployment's own store through the product's assurance tools. This test
authors the same record, through the same use cases, in a scratch store, and reads it back: the record
as written is one the product accepts and keeps.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.application.assurance import mutations
from src.infrastructure.assurance.edge_legality import legal_connection_types

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

RISK_NAME = "A user or their agent copies assurance content into engagement content"
RISK_TEXT = (
    "Owner risk acceptance, 2026-11-27 (Q-A): no per-token bar on combining assurance clearance with "
    "engagement write; a token's clearance is its user's. Copying from the assurance store into engagement "
    "content by a user, by hand in the browser or through an agent the user has given access, is accepted; "
    "a per-token bar would only move the risk. Mitigations: clearance applied on every read "
    "(ACN@1781181668, SC15, SC16); read counts per principal and scope cell, TLP level included, in the "
    "decision log (SC25); token scope and mandatory expiry (SC02); first-use-from-new-address flags (SC21). "
    "A detective check fingerprinting assurance passages was considered and dropped (catches verbatim "
    "copies only; backlog B148): it is not a control here."
)
TREATED_BY = ("SC02", "SC15", "SC16", "SC21", "SC25")


class _Archive:
    def __init__(self) -> None:
        self.entries: list[str] = []

    def append(self, action: str, **_kwargs: object) -> None:
        self.entries.append(action)


def _created(result: Any) -> str:
    assert isinstance(result, mutations.MutationOk), result
    return str(result.payload["node_id"])


def _node(store: Any, archive: _Archive, node_type: str, name: str, **fields: Any) -> str:
    filed = _analysis(store)
    created = mutations.create_node(store, archive, node_type=node_type, name=name, analysis_id=filed, **fields)
    return _created(created)


def _analysis(store: Any) -> str:
    """The STPA-Sec analysis every node of the record is filed in, as the record's own analysis is."""
    existing = store.list_analyses()
    if existing:
        return str(existing[0]["analysis_id"])
    return str(store.create_analysis("Multi-user access control (STPA-Sec)", "STPA", tlp="TLP:WHITE"))


def _edge(store: Any, archive: _Archive, source: str, target: str, conn_type: str) -> None:
    added = mutations.add_edge(
        store, archive, source_id=source, target_id=target, conn_type=conn_type,
        legal_connection_types=legal_connection_types,
    )
    assert isinstance(added, mutations.MutationOk), added


def test_the_copy_risk_is_recorded_with_treatment_accept(unlocked_store: Any) -> None:
    archive = _Archive()
    hazard = _node(
        unlocked_store, archive, "hazard", "A principal reads content outside its grant",
        concern_class="security", tlp="TLP:GREEN",
    )
    owner = _node(
        unlocked_store, archive, "control-structure-node", "System owner",
        node_role="controller", concern_class="security", tlp="TLP:GREEN",
    )
    controls = {
        name: _node(unlocked_store, archive, "assurance-constraint", name, concern_class="security", tlp="TLP:GREEN")
        for name in TREATED_BY
    }

    risk = _node(
        unlocked_store, archive, "risk", RISK_NAME, content_text=RISK_TEXT, concern_class="security",
        tlp="TLP:GREEN",
        attributes={
            "likelihood": "possible", "impact": "major", "treatment": "accept", "owner": "System owner",
            "review_date": "2027-05-27",
        },
    )
    _edge(unlocked_store, archive, risk, hazard, "assesses")
    for control in controls.values():
        _edge(unlocked_store, archive, risk, control, "treated-by")
    _edge(unlocked_store, archive, owner, risk, "accountable-for")

    recorded = unlocked_store.get_node(risk)
    assert recorded["name"] == RISK_NAME
    assert json.loads(recorded["attributes_json"])["treatment"] == "accept"
    edges = {(edge["conn_type"], edge["target_id"]) for edge in unlocked_store.list_edges(source_id=risk)}
    assert ("assesses", hazard) in edges
    assert {("treated-by", control) for control in controls.values()} <= edges
    assert unlocked_store.list_edges(source_id=owner, target_id=risk, conn_type="accountable-for")
