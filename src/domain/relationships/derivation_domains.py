"""Which derivation domain an entity type belongs to.

The one question both halves of the derivation rules need: the restrictions declare which domains a
derived relationship may cross, and the derivation itself asks each endpoint which domain it is in.

Both had a copy — of the vocabulary *and* of the classification, byte-identically — because
``relationship_derivation`` already imports ``relationship_derivation_restrictions``, so the second
copy was the only way to ask the question from the lower module. A third module below both is what
that cycle was asking for.

**A known boundary debt, named rather than hidden.** The layer names below are ArchiMate's, sitting
in the generic relationship core. ``test_core_names_no_module_vocabulary`` records this class of leak
and deliberately does not cover it: the ontology should declare which derivation domain each of its
layers is, and this function should ask. Consolidating the two copies does not fix that — it makes it
one thing to fix instead of two that can disagree.
"""

from __future__ import annotations

from typing import Literal, cast

from src.domain.ontology_representation.ontology_types import EntityTypeInfo

DerivationDomain = Literal["motivation", "strategy", "core", "implementation_migration", "relationships"]

#: The derivation domain of each layer. The four core layers derive as one domain: a relationship
#: crossing between them is not crossing a derivation boundary.
_DOMAIN_OF_LAYER: dict[str, DerivationDomain] = {
    **dict.fromkeys(("business", "application", "technology", "common"), cast(DerivationDomain, "core")),
    "implementation": "implementation_migration",
    "motivation": "motivation",
    "strategy": "strategy",
}


def derivation_domain(info: EntityTypeInfo) -> DerivationDomain:
    """The derivation domain ``info`` belongs to, from its class and its hierarchy.

    A junction is in ``relationships`` whatever its hierarchy says: it stands for a relationship
    rather than for anything a layer contains.
    """
    if "junction" in info.classes:
        return "relationships"
    if not info.hierarchy:
        raise ValueError(f"entity type {info.artifact_type!r} has no hierarchy")
    domain = _DOMAIN_OF_LAYER.get(info.hierarchy[0])
    if domain is None:
        raise ValueError(f"entity type {info.artifact_type!r} has unknown derivation domain {info.hierarchy[0]!r}")
    return domain


def derives(info: EntityTypeInfo | None) -> bool:
    """Whether relationships are derived through ``info``: an element of a layer the rules know.

    A junction stands for a relationship, and a type of an ontology that declares no derivation
    domain takes no part: neither is an end or a step of a derived relationship.
    """
    if info is None or "junction" in info.classes or not info.hierarchy:
        return False
    return info.hierarchy[0] in _DOMAIN_OF_LAYER
