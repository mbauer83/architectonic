"""The notation each relation a stored diagram draws is declared in, joined to the aliases a picture draws it under.

For the step that finishes a picture's relation notation after PlantUML (`notation_correction`): which line
is which relation, and how that relation's type is drawn. The join is the one a layout uses
(`relations_drawn_between`), so a corrected line and a laid-out line are the same line. A diagram whose type
keeps the notation its renderer drew states nothing here, and its picture is not read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol

from src.application.modeling.diagram_identities import StatedAlias, alias_by_instance, relations_drawn_between
from src.application.modeling.diagram_layout_statement import DeclaresElementKinds, own_shapes_of, relations_stated
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.drawn_notation import NotatedRelation
from src.domain.ontology_representation.relation_notation import parse_relation_notation


class DeclaresRelationNotation(DeclaresElementKinds, Protocol):
    """What this asks of the ontology besides the element kinds: whether a type's pictures are drawn in the
    declared notation of their relations."""

    def finishes_relation_notation(self, diagram_type: str) -> bool: ...


def notated_relations(
    frontmatter: Mapping[str, object],
    ontology: DeclaresRelationNotation,
    notation_of: Callable[[str], Mapping[str, str]],
    stated_alias: StatedAlias,
) -> dict[str, NotatedRelation]:
    """Each relation *frontmatter*'s diagram draws, by key, with its drawn ends and declared notation.

    *notation_of* answers a connection type's declared notation (`ConnectionSemantics.relation_notation`);
    *stated_alias* the alias each element's record states, which the picture draws it under.
    Empty for a diagram whose type keeps its renderer's notation, and without a relation whose type is unstated.
    """
    if not ontology.finishes_relation_notation(diagram_type_of(frontmatter)):
        return {}
    stated = {key: relation for key, relation in relations_stated(frontmatter).items() if relation.conn_type}
    drawn = relations_drawn_between(
        stated, alias_by_instance(frontmatter, stated_alias, own_shapes_of(frontmatter, ontology)),
    )
    return {
        key: NotatedRelation(ends, parse_relation_notation(notation_of(stated[key].conn_type)))
        for key, ends in drawn.items()
    }
