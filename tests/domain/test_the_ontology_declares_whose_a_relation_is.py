"""Each connection type declares whose its relations are: the source end's, or either end's.

Who may make, change or remove a relation is a decision about authority, so the ontology states it per
type; it is not read off `symmetric`, which says only that a relation has no direction. The shipped
ontology gives a directed relation to its source — the end that states it — and an association, which
says the same of both ends, to either.
"""

from __future__ import annotations

import pytest

from src.domain.modules.catalogs import ConnectionSemantics
from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, parse_relation_ownership
from src.ontologies.archimate_4._yaml_data import load_connection_types


@pytest.fixture(scope="module")
def semantics() -> ConnectionSemantics:
    from src.infrastructure.app_bootstrap import build_module_registry, build_runtime_catalogs

    return build_runtime_catalogs(build_module_registry()).connections


def _loaded(**declared: object) -> ConnectionTypeInfo:
    return load_connection_types({"connection_types": {"test": {"test-relation": declared}}})["test-relation"]  # type: ignore[index]


class TestWhatATypeDeclares:
    def test_a_type_that_says_nothing_is_its_sources(self) -> None:
        assert _loaded().ownership == "source"
        assert _loaded(symmetric=True).ownership == "source", "symmetry alone gives nobody authority"

    def test_a_type_may_give_its_relations_to_either_end(self) -> None:
        assert _loaded(symmetric=True, ownership="either").ownership == "either"

    @pytest.mark.parametrize("stated", ["eihter", "both", "target", True, "", ["either"]])
    def test_a_word_that_is_neither_is_refused_naming_the_type(self, stated: object) -> None:
        with pytest.raises(ValueError, match="test-relation.*ownership"):
            parse_relation_ownership(stated, "test-relation")


class TestTheShippedOntology:
    def test_an_association_is_either_ends(self, semantics: ConnectionSemantics) -> None:
        assert semantics.is_symmetric("archimate-association")
        assert semantics.is_either_ends("archimate-association")

    @pytest.mark.parametrize(
        "directed", ["archimate-serving", "archimate-realization", "archimate-composition", "archimate-flow"],
    )
    def test_a_directed_relation_is_its_sources(self, semantics: ConnectionSemantics, directed: str) -> None:
        assert not semantics.is_symmetric(directed)
        assert not semantics.is_either_ends(directed)

    def test_no_directed_type_is_given_to_either_end(self) -> None:
        """One end states a directed relation about the other; the other's editors do not speak for it."""
        from src.infrastructure.app_bootstrap import build_module_registry  # noqa: PLC0415

        registry = build_module_registry()
        misplaced = sorted(
            name for name, info in registry.all_connection_types().items()
            if info.ownership == "either" and not info.symmetric
        )

        assert misplaced == []

    def test_a_relation_of_a_type_nobody_declared_is_its_sources(self, semantics: ConnectionSemantics) -> None:
        assert not semantics.is_either_ends("no-such-relation")
