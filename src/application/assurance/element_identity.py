"""One identity per architecture element in the assurance store: a promoted element's original id.

Promotion moves an element to the enterprise repository under its original id and leaves the engagement a
`global-artifact-reference` — a proxy with an id of its own — to stand for it; the engagement's own relations
then start or end at the proxy. An assurance reference may therefore name the element by either id, and every
per-element read keys its rows by the id it is given (`canonical_entity_key`), so one element read as two:
the failure modes bound by one id and the control structure bound by the other never met.

The element's identity in the assurance store is its original (enterprise) id. A reference is resolved to it
when it is made (`element_key`), and a reference stored before that — or a relation end the architecture
records at the proxy — is read under it (`ElementIdentity.key`). What a proxy stands for is read by the one
owner of that reading, `modeling.enterprise_reference`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.application.modeling.enterprise_reference import EntityLookup, proxied_target, references_by_target
from src.domain.artifact_id import canonical_entity_key

if TYPE_CHECKING:
    from src.domain.ontology_representation.artifact_types import EntityRecord


@dataclass(frozen=True)
class ElementIdentity:
    """Which element each proxy stands for, by the stable forms of both ids."""

    originals: Mapping[str, str] = field(default_factory=dict)

    def key(self, artifact_id: str) -> str:
        """The key `artifact_id` is matched under: the stable id of the element, or of the element its proxy
        stands for."""
        stable = canonical_entity_key(artifact_id)
        return self.originals.get(stable, stable)

    def original_of(self, artifact_id: str) -> str | None:
        """The original id `artifact_id` stands for, where it is a proxy's; None otherwise."""
        return self.originals.get(canonical_entity_key(artifact_id))


#: The identity read where no architecture model is reachable: every id is its own element.
AS_GIVEN = ElementIdentity()


def identity_of(entities: Iterable[EntityRecord]) -> ElementIdentity:
    """The identity the proxies among `entities` establish."""
    return ElementIdentity({
        canonical_entity_key(record.artifact_id): canonical_entity_key(target)
        for target, record in references_by_target(entities).items()
    })


def element_key(artifact_id: str, elements: EntityLookup | None) -> str:
    """The key a reference to `artifact_id` is stored under: the stable id of the element, or — where
    `artifact_id` is a proxy's — of the enterprise element it stands for. `elements` None: no model is
    reachable, and the id is taken as given."""
    stable = canonical_entity_key(artifact_id)
    target = None if elements is None else proxied_target(elements.get_entity(stable))
    return canonical_entity_key(target) if target is not None else stable


def as_elements(arch_refs: Sequence[Mapping[str, object]], identity: ElementIdentity) -> list[dict[str, object]]:
    """`arch_refs` with each `arch_artifact_id` read as the element it names (`ElementIdentity.key`)."""
    return [
        {**ref, "arch_artifact_id": identity.key(str(ref.get("arch_artifact_id") or ""))} for ref in arch_refs
    ]


def nodes_referencing(
    arch_artifact_id: str, arch_refs: Sequence[Mapping[str, object]], identity: ElementIdentity,
) -> frozenset[str]:
    """The assurance nodes among `arch_refs` that hold a reference to the element `arch_artifact_id` names.

    Both sides are read as elements: a caller asks by the full slugged id or a proxy's, the store keys
    a reference on the stable id of the original, and compared raw an element with findings shows none.
    """
    element = identity.key(arch_artifact_id)
    return frozenset(
        str(ref["assurance_node_id"]) for ref in as_elements(arch_refs, identity)
        if ref["arch_artifact_id"] == element
    )
