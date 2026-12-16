"""A relationship between two element types is direct, derived or not permitted.

The classifier is given a small catalogue the test writes, so each case states the rule it stands on;
the cases at the end hold the shipped ArchiMate catalogue to the same reading without restating it.
"""

from __future__ import annotations

import pytest

from src.domain.modules.module_catalog import ModuleCatalogBuilder
from src.domain.modules.module_types import ConnectionTypeName, EntityTypeName
from src.domain.ontology_representation.ontology_types import EntityTypeInfo
from src.domain.ontology_representation.type_words import TYPE_IDS
from src.domain.relationships.derivation_domains import derives
from src.domain.relationships.permitted_relationships import PermittedRelationship, PermittedRelationshipSet
from src.domain.relationships.relationship_standing import RelationshipClassifier, RelationshipStanding
from src.ontologies.archimate_4 import module
from src.ontologies.archimate_4._yaml_data import build_permitted_relationships

_COMPOSITION, _SERVING = "archimate-composition", "archimate-serving"
_ASSIGNMENT, _REALIZATION = "archimate-assignment", "archimate-realization"


def _rules(*triples: tuple[str, str, str]) -> PermittedRelationshipSet:
    return PermittedRelationshipSet(frozenset(
        PermittedRelationship(EntityTypeName(source), EntityTypeName(target), ConnectionTypeName(connection))
        for source, connection, target in triples
    ))


def _classifier(direct: PermittedRelationshipSet, storable: PermittedRelationshipSet) -> RelationshipClassifier:
    """The shipped types, connection types and derivation rules over a catalogue the test states."""
    return RelationshipClassifier(
        direct=direct,
        storable_derived=storable,
        entity_types=module.entity_types,
        connection_types=module.connection_types,
        rules=module.derivation_rules,
        restrictions=module.derivation_restrictions,
    )


#: A component serves a function; a process composes the function; a role is assigned to the function.
_DIRECT = _rules(
    ("application-component", _SERVING, "function"),
    ("process", _COMPOSITION, "function"),
    ("role", _ASSIGNMENT, "function"),
    ("function", _REALIZATION, "service"),
    ("service", _SERVING, "process"),
)


def test_a_stated_relationship_is_direct_and_storable() -> None:
    standing = _classifier(_DIRECT, _rules()).standing("application-component", "function", _SERVING)

    assert (standing.standing, standing.storable, standing.routes) == ("direct", True, ())


def test_serving_a_part_derives_serving_the_whole_and_names_the_route() -> None:
    standing = _classifier(_DIRECT, _rules()).standing("application-component", "process", _SERVING)

    assert standing.standing == "derived" and not standing.storable
    assert [route.reads(TYPE_IDS) for route in standing.routes] == [
        f"application-component {_SERVING} function + process {_COMPOSITION} function"
    ]
    assert standing.routes[0].certainty == "certain"


def test_a_derived_relationship_names_every_shortest_route_as_a_set() -> None:
    two_parts = _DIRECT | _rules(
        ("application-component", _SERVING, "event"), ("process", _COMPOSITION, "event"),
    )

    routes = _classifier(two_parts, _rules()).standing("application-component", "process", _SERVING).routes

    assert {route.legs[0].target_type for route in routes} == {"function", "event"}


def test_a_route_may_chain_through_a_relationship_that_is_itself_derived() -> None:
    """role assigned to function, function realizes service, service serves process: two steps."""
    standing = _classifier(_DIRECT, _rules()).standing("role", "process", _SERVING)

    assert standing.derived
    assert [len(route.legs) for route in standing.routes] == [3]


def test_assignment_to_a_part_does_not_lift_to_the_whole() -> None:
    standing = _classifier(_DIRECT, _rules()).standing("role", "process", _ASSIGNMENT)

    assert (standing.standing, standing.routes) == ("not-permitted", ())


def test_a_listed_derived_relationship_is_storable_and_still_reads_as_derived() -> None:
    listed = _rules(("application-component", _SERVING, "process"))

    standing = _classifier(_DIRECT, listed).standing("application-component", "process", _SERVING)

    assert (standing.standing, standing.storable) == ("derived", True)
    assert standing.routes


def test_a_listed_relationship_without_a_route_is_derived_with_none_to_show() -> None:
    listed = _rules(("business-object", _SERVING, "process"))

    standing = _classifier(_DIRECT, listed).standing("business-object", "process", _SERVING)

    assert (standing.standing, standing.storable, standing.routes) == ("derived", True, ())


def test_a_type_of_an_ontology_without_derivation_takes_no_part_and_raises_nothing() -> None:
    """Another ontology's types sit in the same catalogue; they have no derivation domain to ask for."""
    foreign = EntityTypeInfo(
        artifact_type="constraint-of-another-ontology", prefix="XCN", hierarchy=("assurance",), classes=(),
        create_when="", never_create_when="",
    )
    classifier = RelationshipClassifier(
        direct=_DIRECT | _rules(("constraint-of-another-ontology", _SERVING, "function")),
        storable_derived=_rules(),
        entity_types={**module.entity_types, EntityTypeName(foreign.artifact_type): foreign},
        connection_types=module.connection_types,
        rules=module.derivation_rules,
        restrictions=module.derivation_restrictions,
    )

    assert classifier.standing(foreign.artifact_type, "function", _SERVING).standing == "direct"
    assert classifier.standing(foreign.artifact_type, "process", _SERVING).standing == "not-permitted"
    assert classifier.standing("application-component", "process", _SERVING).derived


def test_a_relationship_held_for_members_is_direct_storable_and_no_step_of_a_route() -> None:
    """A relationship an ontology lists as standing for an element's members reads as direct, and a
    route never passes through it: it says nothing about any one member to chain from."""
    held = _rules(("application-component", _SERVING, "function"))
    classifier = RelationshipClassifier(
        direct=_DIRECT - held,
        storable_derived=_rules(),
        entity_types=module.entity_types,
        connection_types=module.connection_types,
        rules=module.derivation_rules,
        restrictions=module.derivation_restrictions,
        for_members=held,
    )

    assert classifier.standing("application-component", "function", _SERVING) == RelationshipStanding(
        "direct", storable=True
    )
    assert classifier.standing("application-component", "process", _SERVING).standing == "not-permitted"


def test_an_unknown_type_is_not_permitted_rather_than_an_error() -> None:
    assert _classifier(_DIRECT, _rules()).standing("no-such-type", "process", _SERVING).standing == "not-permitted"


# ── the catalogue's two lists ─────────────────────────────────────────────────


def test_the_storable_list_is_read_from_its_own_section_in_the_same_rule_format() -> None:
    data = {
        "permitted_relationships": [["function", "service", ["realization"]]],
        "storable_derived_relationships": [["application-component", ["function", "process"], ["serving"]]],
    }
    types = dict(module.entity_types)

    direct = build_permitted_relationships(data, types)
    storable = build_permitted_relationships(data, types, section="storable_derived_relationships")

    assert direct.rules() == _rules(("function", _REALIZATION, "service")).rules()
    assert {(r.source_type, r.target_type) for r in storable.rules()} == {
        ("application-component", "function"), ("application-component", "process"),
    }


def test_a_catalogue_without_a_storable_list_has_none() -> None:
    storable = build_permitted_relationships({}, dict(module.entity_types), section="storable_derived_relationships")

    assert storable.rules() == ()


# ── the shipped catalogue, held to the same reading ───────────────────────────


@pytest.fixture(scope="module")
def shipped() -> RelationshipClassifier:
    builder = ModuleCatalogBuilder()
    builder.register_ontology(module)
    return builder.build().relationship_classifier()


def test_the_shipped_lists_do_not_overlap_and_together_are_what_a_model_may_store(
    shipped: RelationshipClassifier,
) -> None:
    direct, storable = set(shipped.direct.rules()), set(shipped.storable_derived.rules())
    for_members = set(shipped.for_members.rules())

    assert direct and storable and for_members
    assert not direct & storable and not direct & for_members and not storable & for_members
    assert direct | storable | for_members == set(module.permitted_relationships.rules())


def test_an_actor_serving_a_process_is_derived_and_not_stored(shipped: RelationshipClassifier) -> None:
    standing = shipped.standing("business-actor", "process", _SERVING)

    assert standing.derived and not standing.storable and standing.routes


def test_a_component_serving_behaviour_is_derived_and_may_be_stored(shipped: RelationshipClassifier) -> None:
    for behaviour in ("function", "process"):
        standing = shipped.standing("application-component", behaviour, _SERVING)

        assert standing.derived and standing.storable and standing.routes


def test_a_component_serving_a_component_is_derived_and_may_be_stored(shipped: RelationshipClassifier) -> None:
    standing = shipped.standing("application-component", "application-component", _SERVING)

    assert standing.derived and standing.storable


def test_a_component_flowing_to_a_component_is_derived_and_may_be_stored(shipped: RelationshipClassifier) -> None:
    """Owner, 2026-12-12: the specification's table lists the flow as derived; a model may store it."""
    standing = shipped.standing("application-component", "application-component", "archimate-flow")

    assert standing.derived and standing.storable and standing.routes


def test_every_route_is_made_of_direct_relationships_that_join_end_to_end(shipped: RelationshipClassifier) -> None:
    """Whatever the engine derives between two element types, it derives from the catalogue's direct
    relationships: a route that named a derived or an unknown relationship would send a modeller to
    write something the model refuses."""
    for source in ("application-component", "business-actor", "service", "technology-node", "plateau"):
        for (target, connection, forward, _), routes in shipped._reached_from(EntityTypeName(source)).items():
            assert shipped.standing(source, target, connection).standing != "not-permitted" or not forward
            for route in routes:
                end = EntityTypeName(source)
                for leg in route.legs:
                    assert shipped.direct.permits(
                        leg.source_type, leg.target_type, leg.connection_type
                    ), route.reads(TYPE_IDS)
                    assert end in (leg.source_type, leg.target_type), route.reads(TYPE_IDS)
                    end = leg.target_type if leg.source_type == end else leg.source_type
                assert end == target, route.reads(TYPE_IDS)


#: The element that stands for whatever it gathers.
_GROUPING = "grouping"


def test_every_relationship_a_grouping_takes_or_gives_is_direct_and_storable(shipped: RelationshipClassifier) -> None:
    """A relationship to or from a grouping stands for relationships with its members; none is derived."""
    at_grouping = [
        rule for rule in module.permitted_relationships.rules() if _GROUPING in (rule.source_type, rule.target_type)
    ]
    derived = [
        f"{rule.source_type} {rule.connection_type} {rule.target_type}"
        for rule in at_grouping
        if shipped.standing(rule.source_type, rule.target_type, rule.connection_type) != RelationshipStanding(
            "direct", storable=True
        )
    ]

    assert at_grouping and derived == []


@pytest.mark.parametrize(("source", "connection", "target"), [
    ("application-component", "archimate-composition", _GROUPING),
    ("application-component", _SERVING, _GROUPING),
    (_GROUPING, _SERVING, "application-component"),
    (_GROUPING, _ASSIGNMENT, "function"),
])
def test_a_grouping_at_either_end_reads_as_direct(
    shipped: RelationshipClassifier, source: str, connection: str, target: str,
) -> None:
    assert shipped.standing(source, target, connection) == RelationshipStanding("direct", storable=True)


def test_a_relationship_held_for_a_groupings_members_is_no_step_of_a_route(shipped: RelationshipClassifier) -> None:
    """Composing into a grouping and the grouping composing something else does not compose the two:
    what such a relationship stands for is the grouping's members, not one element to chain from."""
    assert shipped.standing("business-actor", "data-object", "archimate-composition").standing == "not-permitted"
    held = set(shipped.for_members.rules())
    for source in ("application-component", "business-actor", "service", "technology-node", "grouping"):
        for routes in shipped._reached_from(EntityTypeName(source)).values():
            assert not [route.reads(TYPE_IDS) for route in routes if held & set(route.legs)]


@pytest.mark.parametrize("junction", ["and-junction", "or-junction"])
def test_a_relationship_to_or_from_a_junction_reads_as_direct(shipped: RelationshipClassifier, junction: str) -> None:
    direct = RelationshipStanding("direct", storable=True)

    assert shipped.standing("application-component", junction, _SERVING) == direct
    assert shipped.standing(junction, "process", _SERVING) == direct


#: Ends whose storable relationships the derivation rules are not expected to reach: a global reference
#: is judged as the type it references, never as itself.
_NOT_DERIVED_BY_RULE = frozenset({"global-artifact-reference"})


def test_every_storable_derived_relationship_has_a_route_or_a_stated_reason(shipped: RelationshipClassifier) -> None:
    """The storable list and the derivation rules agree, with no copy of the specification's tables:
    what the list calls derived, the rules can derive from direct relationships."""
    unexplained = [
        f"{rule.source_type} {rule.connection_type} {rule.target_type}"
        for rule in shipped.storable_derived.rules()
        if not {rule.source_type, rule.target_type} & _NOT_DERIVED_BY_RULE
        and derives(shipped.entity_types.get(rule.source_type))
        and derives(shipped.entity_types.get(rule.target_type))
        and not shipped.routes(rule.source_type, rule.target_type, rule.connection_type)
    ]

    assert unexplained == []
