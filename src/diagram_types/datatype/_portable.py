"""What a portable file of a data-type diagram may carry: the classifiers, packages and association nodes,
and the structural relations between them.

A classifier is shown with its kind and whether it is abstract, which its card draws. Its role, provenance,
tags and consistency rules, and an attribute's role, provenance and notes, are not drawn and do not leave;
what the card draws of its attributes and its note leaves only as the picture shows it. Package membership
is where a classifier is drawn, not a relation.
"""

from __future__ import annotations

from src.domain.diagrams.portable_contents import PortableContents, PortableKind

DATATYPE_PORTABLE_CONTENTS = PortableContents(
    elements={
        "classifier": PortableKind(shown=frozenset({"classifier_kind", "is_abstract"})),
        "package": PortableKind(),
        "association_node": PortableKind(),
    },
    relation_types=frozenset({
        "dt-association", "dt-aggregation", "dt-composition", "dt-generalization", "dt-dependency",
        "dt-realization", "dt-association-end",
    }),
)
