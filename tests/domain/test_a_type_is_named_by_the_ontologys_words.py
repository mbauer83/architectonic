"""A relation type and an element type are named to a reader by the words the ontology declares.

The ontology's `label` is the one statement; `DeclaredTypeWords` is what a sentence-writer is handed and
`types.generated.ts` is what the frontend receives, both read through `words`. Before the ontology declared
relation words, the backend's advice said `'archimate-composition'` while the GUI said `composition` from a
hand-written prefix strip, and a data-type relation was announced as `dt-association`.
"""

from __future__ import annotations

import pytest

from src.domain.ontology_representation.ontology_types import ConnectionTypeInfo, EntityTypeInfo
from src.domain.ontology_representation.type_words import TYPE_IDS, DeclaredTypeWords
from src.infrastructure.app_bootstrap import build_module_registry, build_runtime_catalogs

_REGISTRY = build_module_registry(complete_vocabulary=True)
_WORDS = DeclaredTypeWords(build_runtime_catalogs(_REGISTRY).ontology)


@pytest.mark.parametrize(
    ("connection_type", "words"),
    [
        ("archimate-composition", "composition"),
        ("archimate-serving", "serving"),
        ("dt-association", "association"),
        ("dt-aggregation", "aggregation"),
        ("dt-composition", "composition"),
        ("dt-generalization", "generalization"),
        ("dt-dependency", "dependency"),
    ],
)
def test_a_namespaced_relation_type_is_named_by_its_declared_words(connection_type: str, words: str) -> None:
    assert _WORDS.relation(connection_type) == words


def test_every_registered_relation_type_says_its_name_without_a_notation_namespace() -> None:
    """The invariant the table stands for: no ArchiMate or data-type relation reads with its namespace."""
    namespaced = {
        name: info.words
        for name, info in _REGISTRY.all_connection_types().items()
        if str(name).startswith(("archimate-", "dt-")) and info.words.startswith(("archimate-", "dt-"))
    }
    assert namespaced == {}


def test_an_element_type_reads_as_its_declared_label_else_as_its_id_in_words() -> None:
    assert _WORDS.element("application-interface") == "application interface"
    declared = next(info for info in _REGISTRY.all_entity_types().values() if info.label)
    assert _WORDS.element(declared.artifact_type) == declared.label


def test_a_type_the_ontology_does_not_declare_reads_as_its_id() -> None:
    assert _WORDS.relation("no-such-relation") == "no-such-relation"
    assert _WORDS.element("no-such-element") == "no such element"


def test_a_label_is_read_where_declared_and_the_id_stands_in_where_not() -> None:
    assert ConnectionTypeInfo(artifact_type="x-flows", conn_lang="x", label="flows").words == "flows"
    assert ConnectionTypeInfo(artifact_type="x-flows", conn_lang="x").words == "x-flows"
    entity = EntityTypeInfo(
        artifact_type="work-item", prefix="W", hierarchy=(), classes=(), create_when="", never_create_when="",
    )
    assert entity.words == "work item"


def test_type_ids_name_each_type_by_its_id() -> None:
    assert (TYPE_IDS.relation("archimate-serving"), TYPE_IDS.element("business-actor")) == (
        "archimate-serving",
        "business-actor",
    )
