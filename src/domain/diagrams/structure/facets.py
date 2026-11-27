"""The facets a diagram type states its structure in — one closed vocabulary for every type.

A facet is one rule over a diagram's own content: what a kind must live in, how many of a connection
an end may carry, which field orders what, what a deletion takes with it. A type module states its
facets in its `ontology.yaml`; the declaration reader is the one place that turns that YAML into
these values, and the evaluator is the one place that applies them. Neither names a type's
vocabulary: `swimlane`, `message` and `classifier` appear only as data.

Kinds and connection types are plain strings here because every value arrives from a YAML file and
nothing branches on a particular one; what is closed is the *facet* sum, which every consumer matches
exhaustively.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

#: How hard a facet speaks. A refusal is a contradiction a write may not introduce; a warning is a
#: gap the author is told about and may leave (two lanes to start, Q2); advice is a modelling
#: heuristic and only a module rule gives it.
FacetSeverity = Literal["refuse", "warn"]
ModuleRuleSeverity = Literal["refuse", "warn", "advise"]

EndDirection = Literal["out", "in"]
#: What an end bound means beyond its count. `placement`: the far end is what the node lives in —
#: so it must exist first, and deleting it asks what happens to what it holds. `span`: the far ends
#: are what the node groups.
EndRole = Literal["placement", "span"]
Axis = Literal["x", "y", "flow"]
SpanNesting = Literal["nested-or-disjoint", "disjoint"]
Position = Literal["first", "last"]
ValueGrammar = Literal["multiplicity"]
UniqueScope = Literal["diagram", "workspace"]


@dataclass(frozen=True)
class Condition:
    """`field` holds one of `values` (`holds: in`), or holds none of them (`holds: not-in`)."""

    field: str
    values: frozenset[str]
    holds: Literal["in", "not-in"] = "in"

    def is_met_by(self, fields: Mapping[str, object]) -> bool:
        stated = fields.get(self.field)
        inside = isinstance(stated, str | bool | int) and str(stated).lower() in self.values
        return inside if self.holds == "in" else not inside


@dataclass(frozen=True)
class NodesOf:
    """The nodes of one kind, as the subject of a facet that may also govern connections."""

    kind: str


@dataclass(frozen=True)
class LinksOf:
    """The connections of one type, as a facet's subject."""

    connection: str


type Subject = NodesOf | LinksOf


@dataclass(frozen=True)
class EndBound:
    """How many `connection`s a node of `kind` carries in `direction`, to nodes of `ends`.

    The generalisation of `required_connections`: a `[0, 1]` bound (at most one outgoing flow) is
    as sayable as a `[1, 1]` one, and `when` limits a bound to the nodes it applies to (a lost
    message has no receiver). An empty `ends` admits any far end.
    """

    kind: str
    connection: str
    direction: EndDirection
    ends: tuple[str, ...]
    minimum: int
    maximum: int | None
    role: EndRole | None = None
    when: Condition | None = None
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class PermittedEnd:
    """The (source kind, target kind) pairs a diagram-local `connection` may join."""

    connection: str
    pairs: frozenset[tuple[str, str]]
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class Parts:
    """A kind owns an ordered `collection` of parts, admitted only where `admitted_when` holds.

    `unique_by` names the field two parts may not share (`self` for a list of plain values).
    """

    kind: str
    collection: str
    admitted_when: Condition | None
    unique_by: str | None
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class KindCardinality:
    """How many nodes of `kind` a diagram holds. Below `minimum` is a drafting gap (warned);
    above `maximum` is a contradiction (refused). Read from the entity type's own `min`/`max`."""

    kind: str
    minimum: int
    maximum: int | None


@dataclass(frozen=True)
class FieldCardinality:
    """How many items `field` holds on a node of `kind` where `when` holds."""

    kind: str
    field: str
    when: Condition | None
    minimum: int
    maximum: int | None
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class RequiredField:
    """Fields a node of `kind` must state. Read from the properties the ontology marks required."""

    kind: str
    fields: tuple[str, ...]
    severity: FacetSeverity = "warn"


@dataclass(frozen=True)
class Ordering:
    """Which array orders `kind` and along which axis; `collection` names a part collection whose
    own order is meant. `temporal`: the order is time, so moving one is a change of meaning."""

    kind: str
    axis: Axis
    temporal: bool = False
    collection: str | None = None


@dataclass(frozen=True)
class Span:
    """A node of `kind` names a contiguous range of `over` nodes by `start` and `end` — once, or once
    per item of `operands`. Ranges run forward and nest or stay apart as `nesting` says."""

    kind: str
    operands: str | None
    start: str
    end: str
    over: str
    nesting: SpanNesting
    severity: FacetSeverity = "refuse"


#: What happens to a reference when the node it names is deleted. `remove-value`: the id leaves
#: the field (and a node left below its minimum goes); `reanchor-previous`: it moves to the nearest
#: earlier node of the same kind; `ask`: the deletion is held until the author clears or retargets.
ReferenceDeletion = Literal["remove-value", "reanchor-previous", "ask"]


@dataclass(frozen=True)
class Reference:
    """A field of a node of `kind` names other nodes (`to`), connections (`to_connections`) or the
    node's own parts (`to_own_part`). `path` steps into lists with `[]`: `attributes[].type.id`.

    `enforced_by` names an existing rule that already reports a dangling value, so the evaluator does
    not report it twice; the facet still governs offers and deletion.
    """

    kind: str
    path: str
    to: tuple[str, ...] = ()
    to_connections: tuple[str, ...] = ()
    to_own_part: str | None = None
    minimum: int = 0
    maximum: int | None = None
    exactly_one_when: Condition | None = None
    on_target_delete: ReferenceDeletion = "remove-value"
    enforced_by: str | None = None
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class OccurrenceOrder:
    """A node of `kind` where `when` holds is the `position` occurrence on the timeline of the node
    at its `end` connection — and, `once`, the only such one there."""

    kind: str
    when: Condition
    end: str
    position: Position
    once: bool
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class PairedMarkers:
    """Boolean fields that open and close a span on the node at each one's end, in array order: a
    close with nothing open on that node is a contradiction. Spans nest last-in, first-out."""

    kind: str
    open_field: str
    open_end: str
    close_field: str
    close_end: str
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class Acyclic:
    """`connection` forms no cycle, and joins no node to itself."""

    connection: str
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class KindCompatibility:
    """Which value of `field` at the source may join which at the target, through `connection`."""

    connection: str
    field: str
    permits: frozenset[tuple[str, str]]
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class ExclusiveTarget:
    """A target is claimed by at most one source of `connection`. Read from `exclusive_target`."""

    connection: str
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class EndMultiplicity:
    """The multiplicity `field` of a `connection` has an upper bound of at most `upper_at_most`."""

    connection: str
    field: str
    upper_at_most: int
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class ValueForm:
    """Every value at `path` on `subject` is written in `grammar`."""

    subject: Subject
    path: str
    grammar: ValueGrammar
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class Unique:
    """No two nodes of `kind` share `field` within `scope` — or, with `collection`, no two parts of
    one node. `binding` names the model element a node is bound to. `enforced_by` as `Reference`."""

    kind: str
    field: str
    scope: UniqueScope = "diagram"
    collection: str | None = None
    enforced_by: str | None = None
    severity: FacetSeverity = "warn"


@dataclass(frozen=True)
class Entry:
    """At most one node of `over` has no incoming connection of `through`: one place a flow begins."""

    over: tuple[str, ...]
    through: tuple[str, ...]
    severity: FacetSeverity = "warn"


@dataclass(frozen=True)
class Undrawn:
    """Declared, so its rules hold, but not yet drawn by the type's renderer: storing one would put
    content in the file the picture silently leaves out. With `field`, only records stating one of
    `values` there are — or, with no `values`, stating the field at all."""

    subject: Subject
    field: str | None = None
    values: frozenset[str] = frozenset()
    severity: FacetSeverity = "refuse"


@dataclass(frozen=True)
class ModuleRule:
    """A rule no facet can state, named by the code its type module reports it under."""

    code: str
    severity: ModuleRuleSeverity


type Facet = (
    EndBound | PermittedEnd | Parts | KindCardinality | FieldCardinality | RequiredField | Ordering
    | Span | Reference | OccurrenceOrder | PairedMarkers | Acyclic | KindCompatibility | ExclusiveTarget
    | EndMultiplicity | ValueForm | Unique | Entry | Undrawn | ModuleRule
)
