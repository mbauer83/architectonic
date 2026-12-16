"""Whether a relationship between two element types is direct, derived or neither.

An ontology states two lists: the relationships that hold *directly* between two element types, and
the derived ones that may nevertheless be *stored* in a model. It may state a third: the relationships
an element that gathers others holds *for its members*, each standing for relationships with what it
gathers. Those are direct too, but no route passes through one: it names no single member a chain
could continue from. Everything else that is permitted at all is derived — it follows from two direct
relationships that meet at a third element — and is found here by the same pairwise composition the
read side derives stored relations with (`relationship_derivation.compose`), asked of element types
instead of elements. So the write refusal, the verifier's advice and the authoring guidance answer
from one reading of the rules.

A *route* is a chain of direct relationships that composes, step by step, to the derived one. A
derived relationship usually has several, and none of them is "the" route: they are reported as a set,
shortest first.

The search extends a chain one direct relationship at a time, composing with the same step the
read-side derivation uses, and is bounded (`MAX_LEGS`). A relationship derivable only through a longer
chain, or only by composing two derived relationships with each other, reads as not permitted here.
That errs towards refusing: nothing is called derived without a route to show.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, EntityTypeInfo
from src.domain.ontology_representation.type_words import TYPE_IDS, TypeWords
from src.domain.relationships.derivation_domains import derives
from src.domain.relationships.permitted_relationships import PermittedRelationship, PermittedRelationshipSet
from src.domain.relationships.relationship_derivation import (
    OrientedRelation,
    RulesByRoles,
    compose_either_way,
    rules_by_roles,
)
from src.domain.relationships.relationship_derivation_restrictions import DerivationRestriction
from src.domain.relationships.relationship_derivation_rules import Certainty, CompositionRule

Standing = Literal["direct", "derived", "not-permitted"]

#: The longest chain of direct relationships a route may be.
MAX_LEGS = 6
#: How many routes are kept for one derived relationship; the shortest are kept first.
MAX_ROUTES = 6

_SOURCE, _END, _NEXT = "source", "end", "next"
#: A relationship derived so far: the type at its far end, its connection type, whether it runs from the
#: source, and whether every step so far was certain.
_Reached = tuple[EntityTypeName, ConnectionTypeName, bool, bool]


@dataclass(frozen=True)
class DirectRoute:
    """A chain of direct relationships from which one relationship is derived."""

    legs: tuple[PermittedRelationship, ...]
    certainty: Certainty

    def reads(self, words: TypeWords) -> str:
        """The route as one phrase, each relationship in its own direction, each type named in *words*."""
        return " + ".join(
            f"{words.element(leg.source_type)} {words.relation(leg.connection_type)} {words.element(leg.target_type)}"
            for leg in self.legs
        )

    def walked_from(self, source_type: str) -> tuple[RouteStep, ...]:
        """The route as walked from an element of *source_type* to the far end, one step per relationship.

        Each step names the element type it reaches and whether it is walked in its relationship's own
        direction. A relationship between two elements of the same type reads the same either way, and is
        taken as walked forwards.
        """
        steps: list[RouteStep] = []
        at = source_type
        for leg in self.legs:
            forward = leg.source_type == at
            steps.append(RouteStep(leg.connection_type, leg.target_type if forward else leg.source_type, forward))
            at = steps[-1].reaches
        return tuple(steps)


def _in_id_order(route: DirectRoute) -> str:
    """Where a route sorts among routes of the same length: by its phrase in type ids, so the order is the
    ontology's and not whichever words a sentence later names the types in."""
    return route.reads(TYPE_IDS)


@dataclass(frozen=True)
class RouteStep:
    """One relationship of a route, walked from the derived relationship's source towards its target."""

    connection_type: ConnectionTypeName
    #: The element type the step arrives at; the last step's is the derived relationship's target type.
    reaches: EntityTypeName
    #: Whether the step follows its relationship's own direction, or walks it backwards.
    forward: bool


@dataclass(frozen=True)
class RelationshipStanding:
    """How the ontology regards one relationship between two element types."""

    standing: Standing
    storable: bool
    """Whether a model may hold it: every direct relationship, and a derived one the ontology lists."""
    routes: tuple[DirectRoute, ...] = ()
    """The direct relationships a derived one follows from; empty for a direct relationship."""

    @property
    def derived(self) -> bool:
        return self.standing == "derived"


@dataclass(frozen=True)
class RelationshipClassifier:
    """One catalogue's relationships, read as direct, derived or not permitted."""

    direct: PermittedRelationshipSet
    storable_derived: PermittedRelationshipSet
    entity_types: Mapping[EntityTypeName, EntityTypeInfo]
    connection_types: Mapping[ConnectionTypeName, ConnectionTypeInfo]
    rules: tuple[CompositionRule, ...]
    restrictions: tuple[DerivationRestriction, ...]
    for_members: PermittedRelationshipSet = field(default_factory=PermittedRelationshipSet.empty)
    """Direct relationships an element holds for the elements it gathers; never a step of a route."""

    def standing(self, source_type: str, target_type: str, connection_type: str) -> RelationshipStanding:
        source, target = EntityTypeName(source_type), EntityTypeName(target_type)
        connection = ConnectionTypeName(connection_type)
        if self._is_direct(source, target, connection):
            return RelationshipStanding("direct", storable=True)
        listed = self.storable_derived.permits(source, target, connection)
        routes = self.routes(source, target, connection)
        if listed or routes:
            return RelationshipStanding("derived", storable=listed, routes=routes)
        return RelationshipStanding("not-permitted", storable=False)

    def routes(
        self, source: EntityTypeName, target: EntityTypeName, connection: ConnectionTypeName
    ) -> tuple[DirectRoute, ...]:
        """The chains of direct relationships from which *connection* from *source* to *target* derives."""
        if source not in self.entity_types or target not in self.entity_types:
            return ()
        reached = self._reached_from(source)
        certain = reached.get((target, connection, True, True), ())
        return certain or reached.get((target, connection, True, False), ())

    def _is_direct(self, source: EntityTypeName, target: EntityTypeName, connection: ConnectionTypeName) -> bool:
        if self._stated.permits(source, target, connection):
            return True
        info = self.connection_types.get(connection)
        return info is not None and info.symmetric and self._stated.permits(target, source, connection)

    @cached_property
    def _stated(self) -> PermittedRelationshipSet:
        """Every relationship that reads as direct: the route legs, and those held for members."""
        return self.direct | self.for_members

    @cached_property
    def _permitted(self) -> PermittedRelationshipSet:
        return self._stated | self.storable_derived

    @cached_property
    def _legs_at(self) -> Mapping[EntityTypeName, tuple[PermittedRelationship, ...]]:
        """The direct relationships touching each type that a route may pass through or end at."""
        at: dict[EntityTypeName, list[PermittedRelationship]] = {}
        for rule in self.direct.rules():
            if rule.connection_type not in self.connection_types or not self._are_elements(rule):
                continue
            at.setdefault(rule.source_type, []).append(rule)
            if rule.target_type != rule.source_type:
                at.setdefault(rule.target_type, []).append(rule)
        return {name: tuple(legs) for name, legs in at.items()}

    def _are_elements(self, rule: PermittedRelationship) -> bool:
        """Whether both ends are elements: a stand-in for a relationship is no place a route passes."""
        return derives(self.entity_types.get(rule.source_type)) and derives(self.entity_types.get(rule.target_type))

    @cached_property
    def _rules_by_roles(self) -> RulesByRoles:
        return rules_by_roles(self.rules)

    @cached_property
    def _reached(self) -> dict[EntityTypeName, Mapping[_Reached, tuple[DirectRoute, ...]]]:
        return {}

    def _reached_from(self, source: EntityTypeName) -> Mapping[_Reached, tuple[DirectRoute, ...]]:
        """Every relationship derivable from *source* within `MAX_LEGS`, each with its shortest routes."""
        if source not in self._reached:
            self._reached[source] = self._search(source)
        return self._reached[source]

    def _search(self, source: EntityTypeName) -> Mapping[_Reached, tuple[DirectRoute, ...]]:
        level: dict[_Reached, list[tuple[PermittedRelationship, ...]]] = {}
        for leg in self._legs_at.get(source, ()):
            for forward in {leg.source_type == source, not leg.target_type == source}:
                end = leg.target_type if forward else leg.source_type
                level.setdefault((end, leg.connection_type, forward, True), []).append((leg,))
        found: dict[_Reached, tuple[DirectRoute, ...]] = {}
        for _ in range(MAX_LEGS - 1):
            following: dict[_Reached, list[tuple[PermittedRelationship, ...]]] = {}
            for reached, chains in level.items():
                for derived, leg in self._extended(source, reached):
                    if derived in found or derived in level:
                        continue
                    kept = following.setdefault(derived, [])
                    kept.extend(
                        route for chain in chains
                        if len(kept) < MAX_ROUTES and (route := (*chain, leg)) not in kept
                    )
            for derived, chains in following.items():
                certainty: Certainty = "certain" if derived[3] else "potential"
                found[derived] = tuple(sorted((DirectRoute(c, certainty) for c in chains), key=_in_id_order))
            level = following
        return found

    def _extended(self, source: EntityTypeName, reached: _Reached) -> Iterator[tuple[_Reached, PermittedRelationship]]:
        """What *reached* becomes when one more direct relationship is joined at its far end."""
        end, connection, forward, certain = reached
        ends = (source, _SOURCE, end, _END) if forward else (end, _END, source, _SOURCE)
        current = self._oriented(*ends, connection, potential_steps=0 if certain else 1)
        for leg in self._legs_at.get(end, ()):
            for outward in {leg.source_type == end, not leg.target_type == end}:
                far = leg.target_type if outward else leg.source_type
                leg_ends = (end, _END, far, _NEXT) if outward else (far, _NEXT, end, _END)
                joined = self._oriented(*leg_ends, leg.connection_type)
                step = self._composed(current, joined, end)
                if step is not None:
                    yield (far, *step), leg

    def _composed(
        self, reached: OrientedRelation, joined: OrientedRelation, through: EntityTypeName
    ) -> tuple[ConnectionTypeName, bool, bool] | None:
        step = compose_either_way(
            reached, joined, self.entity_types[through], self._rules_by_roles, self._permitted, self.restrictions
        )
        if step is None or {step.source_id, step.target_id} != {_SOURCE, _NEXT}:
            return None
        connection = ConnectionTypeName(step.connection_type.artifact_type)
        return connection, step.source_id == _SOURCE, step.certainty == "certain"

    def _oriented(
        self,
        source: EntityTypeName,
        source_id: str,
        target: EntityTypeName,
        target_id: str,
        connection: ConnectionTypeName,
        *,
        potential_steps: int = 0,
    ) -> OrientedRelation:
        return OrientedRelation(
            connection_id=f"{source_id}-{connection}-{target_id}",
            connection_type=self.connection_types[connection],
            source_id=source_id,
            target_id=target_id,
            source_type=source,
            target_type=target,
            source_info=self.entity_types[source],
            target_info=self.entity_types[target],
            potential_steps=potential_steps,
        )
