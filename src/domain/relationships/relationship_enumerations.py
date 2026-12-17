"""The derived-relationship enumerations one read of an unchanging model shares."""

from __future__ import annotations

from collections.abc import Callable
from time import monotonic

from src.domain.modules.module_catalog import ModuleCatalog
from src.domain.relationships.relationship_reachability import (
    DerivationCertaintyPolicy,
    DerivedRelationshipSet,
    RelationshipDerivationRequest,
    RelationshipEnumeration,
    derive_relationships,
)
from src.domain.viewpoints.viewpoint_criteria import IncidentDirection
from src.domain.viewpoints.viewpoint_evaluation_context import CriteriaReadAccess

_Bounds = tuple[int, DerivationCertaintyPolicy, int, int]


class RelationshipEnumerations:
    """The enumerations one read of an unchanging model asks for, one per read access,
    certainty policy and bounds — so every request with the same bounds over that read shares
    one `RelationshipEnumeration`, and no composition is enumerated twice — and the searches
    asked of one request's anchors alone, each run once. Lives for that one read only: it holds
    the enumerations' memoized reads of the model."""

    def __init__(self) -> None:
        self._held: dict[_Bounds, RelationshipEnumeration] = {}
        self._alone: dict[tuple[_Bounds, frozenset[str], IncidentDirection], DerivedRelationshipSet] = {}

    def derive(
        self,
        request: RelationshipDerivationRequest,
        *,
        read_access: CriteriaReadAccess,
        registries: ModuleCatalog,
        now: Callable[[], float] = monotonic,
        checkpoint: Callable[[], None] | None = None,
    ) -> DerivedRelationshipSet:
        """What `derive_relationships` answers for *request*, from the shared enumeration."""
        bounds = request.bounds
        key = _bounds(request, read_access)
        enumeration = self._held.get(key)
        if enumeration is None:
            enumeration = self._held[key] = RelationshipEnumeration(
                request.certainty, bounds.max_hops, bounds.max_relationships,
                read_access=read_access, registries=registries, now=now, checkpoint=checkpoint,
            )
        return enumeration.derive(request.anchors, request.direction, bounds.time_budget_seconds)

    def derive_alone(
        self,
        request: RelationshipDerivationRequest,
        *,
        read_access: CriteriaReadAccess,
        registries: ModuleCatalog,
        now: Callable[[], float] = monotonic,
        checkpoint: Callable[[], None] | None = None,
    ) -> DerivedRelationshipSet:
        """A search over *request*'s anchors alone, under its own budget — asked when the shared
        enumeration stopped before it could decide them; the same question is searched once."""
        key = (_bounds(request, read_access), request.anchors, request.direction)
        if key not in self._alone:
            self._alone[key] = derive_relationships(
                request, read_access=read_access, registries=registries, now=now, checkpoint=checkpoint,
            )
        return self._alone[key]


def _bounds(request: RelationshipDerivationRequest, read_access: CriteriaReadAccess) -> _Bounds:
    return (id(read_access), request.certainty, request.bounds.max_hops, request.bounds.max_relationships)
