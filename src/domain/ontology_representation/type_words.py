"""What a reader calls an element type and a relation type, as the ontology declares it.

The ontology's `label` on a type declaration is the one statement (`EntityTypeInfo.words`,
`ConnectionTypeInfo.words`); this is the lookup a sentence-writer is handed, so a verifier's advice, the
GUI's lists and an announcement never call one type two things. The frontend receives the same table
generated (`tools/ontology/generate_types.py`), not a second hand-written one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from src.domain.ontology_representation.ontology_types import (
    ConnectionTypeInfo,
    EntityTypeInfo,
    element_type_words,
)


class TypeWords(Protocol):
    """How a sentence names a relation type and an element type."""

    def relation(self, connection_type: str) -> str: ...

    def element(self, entity_type: str) -> str: ...


class DeclaresTypes(Protocol):
    """The part of the ontology catalogue the words are read from."""

    def all_entity_types(self) -> Mapping[str, EntityTypeInfo]: ...

    def all_connection_types(self) -> Mapping[str, ConnectionTypeInfo]: ...


@dataclass(frozen=True)
class DeclaredTypeWords:
    """The ontology's words for every type it declares, read from its catalogue as they are asked for. A type
    it does not declare reads as its id does: a relation by the id, an element by the id in words."""

    ontology: DeclaresTypes

    def relation(self, connection_type: str) -> str:
        declared = self.ontology.all_connection_types().get(connection_type)
        return declared.words if declared is not None else connection_type

    def element(self, entity_type: str) -> str:
        declared = self.ontology.all_entity_types().get(entity_type)
        return declared.words if declared is not None else element_type_words(entity_type)


class TypeIds:
    """Types named by their ids — for a sentence whose reader acts on what it names, as an author does on
    a write refusal's alternatives, which are passed back as ids."""

    def relation(self, connection_type: str) -> str:
        return connection_type

    def element(self, entity_type: str) -> str:
        return entity_type


TYPE_IDS = TypeIds()
