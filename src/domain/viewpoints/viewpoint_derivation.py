"""How a viewpoint execution asks for derived relationships: the request built from a term's
direction, certainty and hop bound and the execution's own bounds, answered from the
execution's shared enumeration when it has one (`RegistrySnapshot.derivations`)."""

from __future__ import annotations

from src.domain.relationships.relationship_reachability import (
    DerivationBounds,
    DerivedRelationshipSet,
    RelationshipDerivationRequest,
    derive_relationships,
)
from src.domain.viewpoints.viewpoint_condition_validation import RegistrySnapshot
from src.domain.viewpoints.viewpoint_criteria import IncidentDirection
from src.domain.viewpoints.viewpoint_evaluation_context import CriteriaReadAccess


def derive_for_viewpoint(
    anchors: frozenset[str],
    direction: IncidentDirection,
    *,
    include_potential: bool,
    max_hops: int | None,
    read_access: CriteriaReadAccess,
    registries: RegistrySnapshot,
    alone: bool = False,
) -> DerivedRelationshipSet:
    """The derived relationships incident to *anchors*, from the execution's shared enumeration —
    or, *alone*, from a search over *anchors* alone, once per question in the execution. The caller
    has checked that ``registries.derivation_catalog`` is set."""
    catalog = registries.derivation_catalog
    assert catalog is not None
    request = RelationshipDerivationRequest(
        anchors,
        direction,
        "include_potential" if include_potential else "certain_only",
        DerivationBounds(
            max_hops or registries.derivation_max_hops,
            registries.derivation_max_relationships,
            registries.deadline.limit(registries.derivation_time_budget_seconds),
        ),
    )
    shared = registries.derivations
    derive = derive_relationships if shared is None else shared.derive_alone if alone else shared.derive
    return derive(
        request,
        read_access=read_access,
        registries=catalog,
        now=registries.deadline.now,
        checkpoint=registries.deadline.check,
    )
