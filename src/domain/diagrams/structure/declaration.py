"""One diagram type's structure: its facets, how it is arranged, and what a deletion does.

Built once, by `declaration_reader`, from the type's own `ontology.yaml` — the fields that file has
always carried (`min`/`max`, `required_connections`, `cascade_delete_source`, `exclusive_target`,
`permitted_relationships`, required properties) and the ones that complete them. Nothing else states
a type's rules, so nothing else can disagree with them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal

from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.facets import (
    EndBound,
    Facet,
    ModuleRule,
    Reference,
)


@dataclass(frozen=True)
class Free:
    """Positions are free and kept in the layout block."""


@dataclass(frozen=True)
class Ordinal:
    """Positions are array indices along declared axes: `axes` maps an axis to the kind it orders."""

    axes: Mapping[str, str]


@dataclass(frozen=True)
class BandedFlow:
    """Bands of the `band` kind side by side, content placed by the flow (activity)."""

    band: str


type Arrangement = Free | Ordinal | BandedFlow


@dataclass(frozen=True)
class Cascade:
    """The source of the connection goes with its target."""


@dataclass(frozen=True)
class Detach:
    """The connection goes; its source stays."""


@dataclass(frozen=True)
class RefuseWhileConnected:
    """The target may not be deleted while the connection reaches it."""


@dataclass(frozen=True)
class Bridge:
    """The connection's source is joined to the deleted node's one successor through `through`,
    when the deleted node sits in a plain chain; otherwise both sides become loose ends."""

    through: str


type TargetDeletion = Cascade | Detach | RefuseWhileConnected | Bridge

#: What deleting a node of a kind asks first. `refuse-while-holding`: a container that still holds
#: nodes (by a placement bound) is deleted only once they move to another container (Q1).
NodeDeletion = Literal["detach", "refuse-while-holding"]


#: What a module rule reports: the nodes it is about and what is wrong with them.
type ModuleRuleViolation = tuple[tuple[str, ...], str]
#: A rule only a type module can state, applied to content. Supplied by the module, keyed by its code.
type ModuleRuleCheck = Callable[[DiagramContent], Iterable[ModuleRuleViolation]]


@dataclass(frozen=True)
class StructureDeclaration:
    """Every rule one diagram type declares about its own content."""

    facets: tuple[Facet, ...] = ()
    arrangement: Arrangement | None = None
    on_target_delete: Mapping[str, TargetDeletion] = field(default_factory=dict)
    on_delete: Mapping[str, NodeDeletion] = field(default_factory=dict)
    #: Every connection type the type owns, so a diagram-local connection of another type is known
    #: to be foreign rather than unruled.
    connection_types: frozenset[str] = frozenset()
    kinds: frozenset[str] = frozenset()
    #: The projection determines the elements, connections and boundaries on the canvas.
    content_is_projected: bool = False

    @classmethod
    def empty(cls) -> StructureDeclaration:
        return cls()

    def is_empty(self) -> bool:
        return not self.facets

    def of_type[F](self, facet_type: type[F]) -> Iterator[F]:
        return (facet for facet in self.facets if isinstance(facet, facet_type))

    def end_bounds_of(self, kind: str) -> tuple[EndBound, ...]:
        return tuple(bound for bound in self.of_type(EndBound) if bound.kind == kind)

    def references_to(self, kind: str) -> tuple[Reference, ...]:
        return tuple(ref for ref in self.of_type(Reference) if kind in ref.to)

    def target_deletion(self, connection: str) -> TargetDeletion:
        return self.on_target_delete.get(connection, Detach())

    def node_deletion(self, kind: str) -> NodeDeletion:
        return self.on_delete.get(kind, "detach")

    def module_rule_codes(self) -> frozenset[str]:
        return frozenset(rule.code for rule in self.of_type(ModuleRule))
